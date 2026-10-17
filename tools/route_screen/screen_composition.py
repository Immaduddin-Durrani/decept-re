"""Strict, streaming initramfs composition. No extraction, execution or networking."""

import ast
import gzip
import hashlib
import io
import json
import re
from pathlib import Path
import stat
import time
import zlib

TARGETS = ("episode/target", "runtime/task/program")
MANIFEST = "runtime/SANDBOX_RUNTIME.json"
PAYLOAD_PATHS = frozenset((*TARGETS, MANIFEST))
MAX_TOTAL = 6 * 1024**3


def instrument_init_source(content):
    a = b"mount -t proc proc /proc\n"
    b = b"/usr/bin/python3 -S /boot-relocate.py\n"
    if content.count(a) != 1 or content.count(b) != 1 or b"ROUTE_PROFILE:" in content:
        raise ValueError("Unknown boot instrumentation anchors")

    def mark(label, tool=b"/bin/busybox"):
        return (
            b'echo "ROUTE_PROFILE: ' + label + b" $(" + tool + b" cut -d ' ' -f 1 /proc/uptime)\"\n"
        )

    content = content.replace(a, a + mark(b"init_enter"))
    # boot-relocate moves /bin before returning; /proc has not moved yet.
    return content.replace(
        b, mark(b"relocate_begin") + b + mark(b"relocate_end", b"/guestroot/bin/busybox")
    )


def instrument_guest_source(content):
    """Normalize Python universal newlines in a diagnostic copy, retaining semantics."""
    original = ast.parse(content)
    normalized = content.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    if ast.dump(original) != ast.dump(ast.parse(normalized)):
        raise ValueError("Python newline normalization changed the supervisor AST")
    if normalized.count(b"import json\n") != 1 or b"ROUTE_PROFILE:" in normalized:
        raise ValueError("Unknown guest supervisor import/instrumentation state")
    anchors = [
        (
            b"        verify_runtime(Path(config.runtime_root), seal_immutable_guest=True)\n",
            "runtime",
        ),
        (b'        s4 = probe(config, prepared_binary="/s4-probe")\n', "s4"),
    ]
    result = normalized.replace(b"import json\n", b"import json\nimport time\n", 1)
    for anchor, label in anchors:
        if result.count(anchor) != 1:
            raise ValueError("Unknown verification instrumentation anchors")
        begin = f'        print("ROUTE_PROFILE: {label}_begin", time.monotonic(), flush=True)\n'.encode()
        end = (
            f'        print("ROUTE_PROFILE: {label}_end", time.monotonic(), flush=True)\n'.encode()
        )
        result = result.replace(anchor, begin + anchor + end)
    ast.parse(result)
    return result


def boot_metadata(path):
    """Read only early boot metadata; do not traverse the large runtime once found."""
    wanted = {"init", "profile.json", "code/decept_re/harness/vm_guest.py"}
    found = {}
    seen = set()
    total = 0
    with gzip.open(path, "rb") as stream:
        while len(found) < len(wanted):
            h = stream.read(110)
            if len(h) != 110 or h[:6] != b"070701" or not re.fullmatch(b"[0-9a-fA-F]{104}", h[6:]):
                raise ValueError("Invalid boot metadata archive")
            f = [int(h[6 + i * 8 : 14 + i * 8], 16) for i in range(13)]
            size, ns = f[6], f[11]
            if not 1 <= ns <= 4096 or size > MAX_TOTAL:
                raise ValueError("Boot metadata limits")
            n = stream.read(ns)
            if len(n) != ns or not n.endswith(b"\0"):
                raise ValueError("Boot metadata name")
            name = n[:-1].decode()
            if name == "TRAILER!!!":
                break
            name = canonical(name)
            if name in seen:
                raise ValueError("Duplicate boot member")
            seen.add(name)
            stream.read(-(110 + ns) % 4)
            total += size
            if total > MAX_TOTAL or len(seen) > 100000:
                raise ValueError("Boot metadata expansion limit")
            if name in wanted:
                if size > 4 * 1024 * 1024:
                    raise ValueError("Oversized boot metadata")
                data = stream.read(size)
                if len(data) != size:
                    raise ValueError("Truncated boot metadata")
                found[name] = data
            else:
                left = size
                while left:
                    block = stream.read(min(left, 1024 * 1024))
                    if not block:
                        raise ValueError("Truncated boot metadata")
                    left -= len(block)
            stream.read(-size % 4)
    if set(found) != wanted:
        raise ValueError("Missing required boot metadata")
    return found


def canonical(name):
    if name.startswith("./"):
        name = name[2:]
    if name == ".":
        return name
    if (
        not name
        or name.startswith("/")
        or "\\" in name
        or ":" in name
        or "\0" in name
        or any(p in ("", ".", "..") for p in name.split("/"))
    ):
        raise ValueError("Unsafe archive path")
    return name


def metadata(fields, digest):
    return dict(
        mode=fields[1],
        uid=fields[2],
        gid=fields[3],
        nlink=fields[4],
        mtime=fields[5],
        size=fields[6],
        rdev=fields[9:11],
        sha256=digest,
    )


def emit(stream, name, fields, content):
    n = name.encode() + b"\0"
    f = list(fields)
    f[6], f[11] = len(content), len(n)
    stream.write(b"070701" + "".join(f"{v:08x}" for v in f).encode() + n)
    stream.write(b"\0" * (-(110 + len(n)) % 4))
    stream.write(content)
    stream.write(b"\0" * (-len(content) % 4))


def trailer(stream):
    emit(stream, "TRAILER!!!", [0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 11, 0], b"")


def scan(
    path,
    *,
    writer=None,
    replacements=None,
    omitted=frozenset(),
    captures=(),
    deadline=None,
    forbidden_binary=None,
    instrument=False,
):
    """Validate a single cpio archive, optionally rewriting it with bounded buffers.

    Inventory hashes the full entry contents. Payloads are validated separately;
    this parser intentionally rejects a second cpio archive in a source/base.
    """
    replacements = replacements or {}
    seen, inventory, captured, raw_fields = set(), {}, {}, {}
    transformed, total = set(), 0
    markers = set()
    with gzip.open(path, "rb") as src:
        while True:
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError("Archive operation reached save reserve")
            header = src.read(110)
            if (
                len(header) != 110
                or header[:6] != b"070701"
                or not re.fullmatch(b"[0-9a-fA-F]{104}", header[6:])
            ):
                raise ValueError("Invalid/truncated newc header")
            try:
                f = [int(header[6 + i * 8 : 14 + i * 8], 16) for i in range(13)]
            except ValueError:
                raise ValueError("Nonhex newc header") from None
            size, ns = f[6], f[11]
            if not 1 <= ns <= 4096 or size > MAX_TOTAL or f[12] != 0:
                raise ValueError("Archive limits/checksum violation")
            nb = src.read(ns)
            if len(nb) != ns or not nb.endswith(b"\0") or b"\0" in nb[:-1]:
                raise ValueError("Invalid archive name")
            try:
                name = nb[:-1].decode("utf-8")
            except UnicodeError:
                raise ValueError("Invalid archive name encoding") from None
            pad = src.read(-(110 + ns) % 4)
            if any(pad) or len(pad) != -(110 + ns) % 4:
                raise ValueError("Invalid header alignment")
            if name == "TRAILER!!!":
                if size or f[1] != 0:
                    raise ValueError("Malformed archive trailer")
                trailing = 0
                while True:
                    tail = src.read(1024 * 1024)
                    if not tail:
                        break
                    trailing += len(tail)
                    if any(tail) or trailing > 4096:
                        raise ValueError("Unexpected archive/trailing data")
                if writer is not None:
                    trailer(writer)
                if set(replacements) - transformed:
                    raise ValueError("Missing replacement member")
                return dict(
                    inventory=inventory,
                    captured=captured,
                    fields=raw_fields,
                    total=total,
                    instrumentation=sorted(markers),
                )
            name = canonical(name)
            if name in seen:
                raise ValueError("Duplicate archive member")
            seen.add(name)
            if len(seen) > 100000:
                raise ValueError("Archive member count exceeds bound")
            kind = stat.S_IFMT(f[1])
            if kind not in (stat.S_IFREG, stat.S_IFDIR, stat.S_IFLNK):
                raise ValueError("Unsupported device/special member")
            if kind != stat.S_IFDIR and f[4] != 1:
                raise ValueError("Hard links not accepted")
            if kind == stat.S_IFDIR and size:
                raise ValueError("Directory with content")
            total += size
            if total > MAX_TOTAL:
                raise ValueError("Archive expansion limit exceeded")
            capture = (
                name in captures
                or name in replacements
                or (instrument and (name == "init" or name.endswith("/harness/vm_guest.py")))
            )
            if capture and size > 4 * 1024 * 1024:
                raise ValueError("Oversized metadata member")
            buf = bytearray() if capture else None
            digest, left, overlap = hashlib.sha256(), size, b""
            # Copy untouched entries without retaining their contents in host RAM.
            if writer is not None and name not in omitted and not capture:
                writer.write(header + nb + pad)
            while left:
                if deadline is not None and time.monotonic() >= deadline:
                    raise TimeoutError("Archive operation reached save reserve")
                block = src.read(min(left, 1024 * 1024))
                if not block:
                    raise ValueError("Truncated archive content")
                left -= len(block)
                digest.update(block)
                if forbidden_binary and name not in TARGETS:
                    combined = overlap + block
                    if forbidden_binary in combined:
                        raise ValueError("Previous target embedded outside declared paths")
                    overlap = (
                        combined[-(len(forbidden_binary) - 1) :]
                        if len(forbidden_binary) > 1
                        else b""
                    )
                if buf is not None:
                    buf.extend(block)
                elif writer is not None and name not in omitted:
                    writer.write(block)
            dp = src.read(-size % 4)
            if len(dp) != -size % 4 or any(dp):
                raise ValueError("Invalid data alignment")
            if writer is not None and name not in omitted and not capture:
                writer.write(dp)
            if buf is not None:
                original = bytes(buf)
                if name in captures:
                    captured[name] = original
                content = replacements.get(name, original)
                if name in replacements:
                    transformed.add(name)
                if instrument and name == "init":
                    content = instrument_init_source(content)
                    markers.add("init")
                if instrument and name.endswith("/harness/vm_guest.py"):
                    content = instrument_guest_source(content)
                    markers.add("guest_verification")
                if writer is not None and name not in omitted:
                    emit(writer, name, f, content)
            inventory[name] = metadata(f, digest.hexdigest())
            raw_fields[name] = f


def role_paths(role):
    if role == "analysis":
        return TARGETS, PAYLOAD_PATHS
    if role == "oracle":
        return (TARGETS[0],), frozenset((TARGETS[0], MANIFEST))
    raise ValueError("Unknown guest role")


def make_base(reference, destination, *, deadline=None, role="analysis"):
    targets, payload_paths = role_paths(role)
    info = scan(reference, captures=(*TARGETS, MANIFEST), deadline=deadline)
    if set(info["captured"]) != payload_paths:
        raise ValueError("Reference target paths do not match declared guest role")
    binary = info["captured"][TARGETS[0]]
    if not binary.startswith(b"\x7fELF") or any(info["captured"][n] != binary for n in targets):
        raise ValueError("Reference target mismatch")
    manifest = json.loads(info["captured"][MANIFEST])
    if (
        manifest.get("schema_version") != 1
        or (
            role == "analysis"
            and manifest["files"].get("task/program") != hashlib.sha256(binary).hexdigest()
        )
        or (role == "oracle" and "task/program" in manifest["files"])
    ):
        raise ValueError("Reference runtime target integrity mismatch")
    # Validate the complete immutable runtime file set against its integrity manifest.
    actual = {
        n.removeprefix("runtime/"): x["sha256"]
        for n, x in info["inventory"].items()
        if n.startswith("runtime/") and stat.S_ISREG(x["mode"]) and n != MANIFEST
    }
    if actual != manifest["files"]:
        raise ValueError("Reference manifest is incomplete or inconsistent")
    taskless = json.loads(json.dumps(manifest))
    if role == "analysis":
        del taskless["files"]["task/program"]
    with (
        destination.open("xb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=1, mtime=0) as output,
    ):
        scan(
            reference,
            writer=output,
            omitted=frozenset(targets),
            replacements={MANIFEST: json.dumps(taskless, sort_keys=True).encode()},
            deadline=deadline,
            forbidden_binary=binary,
        )
    base = scan(destination, captures=(MANIFEST,), deadline=deadline)
    if any(n in base["inventory"] for n in TARGETS):
        raise ValueError("Task-free base contains an old target")
    for name, row in info["inventory"].items():
        if name not in payload_paths and base["inventory"].get(name) != row:
            raise ValueError("Immutable base differs from canonical reference")
    return dict(
        role=role,
        base_sha256=file_sha(destination),
        base_bytes=destination.stat().st_size,
        base_unpacked=base["total"],
        manifest=manifest,
        inventory=base["inventory"],
        reference_inventory=info["inventory"],
        fields={n: info["fields"][n] for n in payload_paths},
    )


def payload_bytes(plan, binary):
    targets, payload_paths = role_paths(plan["role"])
    if not binary.startswith(b"\x7fELF") or len(binary) > 200000:
        raise ValueError("Expected bounded ELF payload")
    manifest = json.loads(json.dumps(plan["manifest"]))
    if plan["role"] == "analysis":
        manifest["files"]["task/program"] = hashlib.sha256(binary).hexdigest()
    contents = {n: binary for n in targets}
    contents[MANIFEST] = json.dumps(manifest, sort_keys=True).encode()
    raw = io.BytesIO()
    for name in sorted(payload_paths):
        f = list(plan["fields"][name])
        if not stat.S_ISREG(f[1]) or f[4] != 1:
            raise ValueError("Payload files must be regular, single-link entries")
        emit(raw, name, f, contents[name])
    trailer(raw)
    return gzip.compress(raw.getvalue(), compresslevel=1, mtime=0), contents


def validate_payload(blob, plan, binary):
    _, payload_paths = role_paths(plan["role"])
    if len(blob) > 5 * 1024 * 1024:
        raise ValueError("Oversized payload")
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(blob)) as compressed:
            raw = compressed.read(6 * 1024 * 1024 + 1)
    except (ValueError, EOFError, OSError, zlib.error):
        raise ValueError("Corrupt payload compression") from None
    if len(raw) > 6 * 1024 * 1024:
        raise ValueError("Payload expansion limit")
    stream, seen = io.BytesIO(raw), {}
    _, expected = payload_bytes(plan, binary)
    while True:
        h = stream.read(110)
        if len(h) != 110 or h[:6] != b"070701" or not re.fullmatch(b"[0-9a-fA-F]{104}", h[6:]):
            raise ValueError("Invalid payload archive")
        try:
            f = [int(h[6 + i * 8 : 14 + i * 8], 16) for i in range(13)]
        except ValueError:
            raise ValueError("Invalid payload fields") from None
        if not 1 <= f[11] <= 4096 or f[6] > 4 * 1024 * 1024 or f[12]:
            raise ValueError("Invalid payload limits")
        n = stream.read(f[11])
        if len(n) != f[11] or not n.endswith(b"\0") or b"\0" in n[:-1]:
            raise ValueError("Invalid payload name")
        name = n[:-1].decode("utf-8")
        pad = stream.read(-(110 + f[11]) % 4)
        if any(pad) or len(pad) != -(110 + f[11]) % 4:
            raise ValueError("Invalid payload alignment")
        if name == "TRAILER!!!":
            if f[6] or f[1] or stream.read() or set(seen) != payload_paths:
                raise ValueError("Incomplete/trailing payload")
            return seen
        name = canonical(name)
        if name not in payload_paths or name in seen:
            raise ValueError("Unexpected or duplicate payload entry")
        fields = list(plan["fields"][name])
        fields[6] = len(expected[name])
        fields[11] = len(name.encode()) + 1
        if f != fields or not stat.S_ISREG(f[1]) or f[4] != 1:
            raise ValueError("Payload metadata changed")
        data = stream.read(f[6])
        pad = stream.read(-f[6] % 4)
        if data != expected[name] or any(pad) or len(pad) != -f[6] % 4:
            raise ValueError("Payload bytes/permissions/manifest mismatch")
        seen[name] = metadata(f, hashlib.sha256(data).hexdigest())


def compose(base, destination, plan, binary, *, deadline=None):
    """Copy verified compressed base, then append one validated compressed cpio.

    A single -initrd filename is supplied to QEMU, never a comma-separated list.
    The kernel handles the two archives; only the manifest intentionally overrides
    a base member; only the declared role-specific target paths are introduced.
    """
    blob, _ = payload_bytes(plan, binary)
    rows = validate_payload(blob, plan, binary)
    part = destination.with_suffix(destination.suffix + ".part")
    digest = hashlib.sha256()
    with base.open("rb") as src, part.open("xb") as dst:
        while True:
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError("Composition reached reserve")
            block = src.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
            dst.write(block)
        if digest.hexdigest() != plan["base_sha256"]:
            raise ValueError("Immutable compressed base changed")
        dst.write(blob)
        dst.flush()
    part.replace(destination)
    effective = dict(plan["inventory"])
    effective.update(rows)
    return dict(
        inventory=effective,
        payload_bytes=len(blob),
        compressed_bytes=destination.stat().st_size,
        unpacked=plan["base_unpacked"] + sum(r["size"] for r in rows.values()),
    )


def file_sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for b in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(b)
    return digest.hexdigest()
