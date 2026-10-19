"""Verified image retirement. Never run models/VMs or delete protected evidence."""

import argparse
import ctypes
import gzip
import hashlib
import inspect
import json
import os
from pathlib import Path
import shutil
import sys
import time
import uuid
import zlib

BLOCK = 1024 * 1024


def sha(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(BLOCK), b""):
            value.update(block)
    return value.hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    with part.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    part.replace(path)


def gzip_header(path):
    with Path(path).open("rb") as stream:
        head = stream.read(10)
        if len(head) != 10 or head[:3] != b"\x1f\x8b\x08" or head[3] & ~8:
            raise ValueError("Unsupported gzip header; preserve original")
        if head[3] & 8:
            for _ in range(4096):
                value = stream.read(1)
                if not value:
                    raise ValueError("Truncated gzip filename")
                head += value
                if value == b"\0":
                    break
            else:
                raise ValueError("Oversized gzip filename")
        return head


def patch_header(path, header):
    old = gzip_header(path)
    if len(old) != len(header):
        raise ValueError("Gzip filename lengths differ; preserve original")
    with Path(path).open("r+b") as stream:
        stream.write(header)


def target_elf(image):
    with gzip.open(image, "rb") as stream:
        for _ in range(100000):
            head = stream.read(110)
            if len(head) != 110 or head[:6] != b"070701":
                raise ValueError("Invalid image archive")
            fields = [int(head[6 + i * 8 : 14 + i * 8], 16) for i in range(13)]
            size, namesize = fields[6], fields[11]
            if not 1 <= namesize <= 4096 or size > 6 * 1024**3:
                raise ValueError("Archive bounds")
            name = stream.read(namesize).rstrip(b"\0").decode().removeprefix("./")
            stream.read(-(110 + namesize) % 4)
            if name == "episode/target":
                if not 0 < size < 200000:
                    raise ValueError("Unexpected target size")
                data = stream.read(size)
                if not data.startswith(b"\x7fELF") or len(data) != size:
                    raise ValueError("Invalid target ELF")
                return data
            if name == "TRAILER!!!":
                break
            left = size
            while left:
                block = stream.read(min(left, BLOCK))
                if not block:
                    raise ValueError("Truncated archive")
                left -= len(block)
            stream.read(-size % 4)
    raise ValueError("Missing original target")


class Guard:
    def __init__(self, root, active, pins):
        self.root, self.active = Path(root).resolve(), Path(active).resolve()
        self.pins = {Path(p).resolve() for p in pins}

    def safe(self, path):
        path = Path(path)
        resolved = path.resolve()
        if (
            not resolved.is_relative_to(self.root)
            or resolved == self.root
            or resolved == self.active
            or resolved.is_relative_to(self.active)
            or resolved in self.pins
            or path.is_symlink()
        ):
            raise ValueError("Protected/live/outside path: " + str(path))
        return resolved


class Retirement:
    def __init__(self, root):
        self.root = root.resolve()
        self.allowance = root / "data/tier0-high-qualification/runs/ALLOWANCE.json"
        allowance = load(self.allowance)
        self.active = Path(allowance["owner_output"]).resolve()
        self.plan_path = self.active / "PLAN.json"
        self.plan_sha = sha(self.plan_path)
        self.plan = load(self.plan_path)
        self.guard = Guard(root, self.active, self.plan["protected_sha256"])
        self.out = root / "data/storage-retirement-20261019"
        self.out.mkdir(exist_ok=False)
        (self.out / "records").mkdir()
        (self.out / "blobs").mkdir()
        (self.out / "work").mkdir()
        self.records, self.kept, self.deleted_bytes = [], [], 0
        self.base_hashes = {}
        self.disk_before = shutil.disk_usage(root).free
        shutil.copyfile(__file__, self.out / "restore.py")
        save(
            self.out / "CONTRACT.json",
            dict(
                active=str(self.active),
                plan_sha256=self.plan_sha,
                protected_files=len(self.guard.pins),
                model_api_calls=0,
                vm_launches=0,
                python=sys.version,
                zlib=zlib.ZLIB_VERSION,
                canonical_bases="retained in place; exact original runtime archives kept",
                restore="python restore.py --restore records/ID.json; refuses existing output",
            ),
        )

    def check(self):
        if Path(load(self.allowance)["owner_output"]).resolve() != self.active:
            raise RuntimeError("Active run changed; stop cleanup for fresh review")
        if sha(self.plan_path) != self.plan_sha:
            raise RuntimeError("Active protected plan changed")

    def blob(self, data):
        digest = hashlib.sha256(data).hexdigest()
        path = self.out / "blobs" / digest
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        if sha(path) != digest:
            raise ValueError("Archived blob mismatch")
        return str(path.relative_to(self.root))

    def retire(self, path, recipe, expected):
        self.check()
        path = self.guard.safe(path)
        actual = sha(path)
        if actual != expected:
            raise ValueError("Source changed before retirement")
        rec = dict(
            id=uuid.uuid4().hex,
            original=str(path.relative_to(self.root)),
            size=path.stat().st_size,
            sha256=actual,
            recipe=recipe,
            state="reconstruction_verified_before_delete",
        )
        record = self.out / "records" / (rec["id"] + ".json")
        save(record, rec)
        self.guard.safe(path).unlink()
        rec["state"] = "retired"
        save(record, rec)
        self.records.append(rec)
        self.deleted_bytes += rec["size"]
        print("RETIRED", rec["original"], round(rec["size"] / 1024**3, 3), "GiB", flush=True)
        self.receipt("running")

    def receipt(self, status):
        save(
            self.out / "SUMMARY.json",
            dict(
                status=status,
                original_active_run=str(self.active),
                protected_plan_sha256=self.plan_sha,
                retired_files=len(self.records),
                logical_bytes_removed=self.deleted_bytes,
                archive_bytes=sum(p.stat().st_size for p in self.out.rglob("*") if p.is_file()),
                disk_free_before=self.disk_before,
                disk_free_now=shutil.disk_usage(self.root).free,
                retained_reasons=self.kept,
                records=[r["id"] for r in self.records],
                model_api_calls=0,
                vm_launches=0,
            ),
        )

    def diagnostic_images(self):
        prior = self.root / "data/tier0-high-qualification/runs/d112aa7a547f46cd98635ea87e1b1226"
        folder = self.root / "data/tier0-high-qualification/diagnostics"
        for path, role in [
            (folder / "recomposed-v1.cpio.gz", "analysis"),
            (folder / "recovered-metadata-v1/analysis.cpio.gz", "analysis"),
            (folder / "recovered-metadata-v1/oracle.cpio.gz", "oracle"),
        ]:
            self.guard.safe(path)
            meta = load(prior / f"BASE-{role}.json")
            base = Path(meta["base_path"])
            if sha(base) != meta["base_sha256"]:
                raise ValueError("Canonical base hash changed")
            with path.open("rb") as stream:
                prefix = hashlib.sha256()
                left = meta["base_bytes"]
                while left:
                    data = stream.read(min(left, BLOCK))
                    if not data:
                        raise ValueError("Short diagnostic image")
                    prefix.update(data)
                    left -= len(data)
                tail = stream.read(6 * BLOCK + 1)
                if len(tail) > 6 * BLOCK:
                    raise ValueError("Diagnostic payload is oversized")
            if prefix.hexdigest() != meta["base_sha256"]:
                raise ValueError("Diagnostic is not a literal canonical base plus payload")
            blob = self.blob(tail)
            expected = sha(path)
            combined = hashlib.sha256()
            for part in [base, self.root / blob]:
                with part.open("rb") as stream:
                    for data in iter(lambda: stream.read(BLOCK), b""):
                        combined.update(data)
            if combined.hexdigest() != expected:
                raise ValueError("Concatenation proof failed")
            self.retire(
                path,
                dict(
                    kind="concat",
                    base=str(base.relative_to(self.root)),
                    base_sha256=meta["base_sha256"],
                    payload=blob,
                ),
                expected,
            )

    def snapshot_builder(self):
        sys.path.insert(0, str(self.root / "tools/route_screen"))
        import high_pipeline as h

        h.dependencies(Path(self.plan["code_root"]))
        from decept_re.kaggle import local_linux as module

        content = "import gzip, json, hashlib\n"
        for name in [
            "GHIDRA_FRESH_CACHE_WRAPPER",
            "GHIDRA_READONLY_WRAPPER",
            "GHIDRA_FRESH_HEADLESS_WRAPPER",
        ]:
            content += name + " = " + repr(getattr(module, name)) + "\n"
        content += "\n" + inspect.getsource(module.stream_target_image)
        path = self.out / "image_builder.py"
        path.write_text(content, encoding="utf-8")
        namespace = {}
        exec(compile(content, str(path), "exec"), namespace)
        return namespace["stream_target_image"], path

    def old_images(self):
        build, builder = self.snapshot_builder()
        groups = {}
        for name in [
            "reference-repeat-v1",
            "gemma-stream-oss-native-v1",
            "reference-retirement-glm-v3",
        ]:
            for easy in sorted((self.root / "data/nim-local-linux" / name).glob("*/easy.cpio.gz")):
                self.guard.safe(easy)
                folder = easy.parent
                settings = load(folder / "SETTINGS.json")
                derived = load(folder / "DERIVED_GUEST.json")
                binary = target_elf(easy)
                binary_sha = hashlib.sha256(binary).hexdigest()
                if binary_sha != load(folder / "FRESH_BINARY.json")["sha256"]:
                    raise ValueError("Fresh ELF evidence disagrees")
                blob = self.blob(binary)
                for role, path, base_folder, options, expected_base in [
                    (
                        "analysis",
                        easy,
                        settings["assets"],
                        {
                            k: derived.get(k)
                            for k in [
                                "guest_command_seconds",
                                "ghidra_read_only",
                                "ghidra_fresh_cache",
                            ]
                        },
                        derived["base_sha256"],
                    ),
                    (
                        "oracle",
                        folder / "oracle.cpio.gz",
                        settings["oracle_assets"],
                        {},
                        load(folder / "ORACLE_IMAGE.json")["assets"]["base.cpio.gz"],
                    ),
                ]:
                    self.guard.safe(path)
                    source = self.root / base_folder / "base.cpio.gz"
                    key = (str(source), binary_sha, json.dumps(options, sort_keys=True))
                    groups.setdefault(key, []).append(
                        dict(
                            path=path,
                            source=source,
                            options=options,
                            base_sha=expected_base,
                            binary=blob,
                            role=role,
                        )
                    )
        for key, items in sorted(groups.items(), key=lambda pair: -len(pair[1])):
            self.check()
            item = items[0]
            source = item["source"]
            if shutil.disk_usage(self.root).free < 2500 * 1024**2:
                raise RuntimeError("Insufficient disk headroom for one verified reconstruction")
            if str(source) not in self.base_hashes:
                self.base_hashes[str(source)] = sha(source)
            if any(x["base_sha"] != self.base_hashes[str(source)] for x in items):
                raise ValueError("Canonical environment differs from recorded input")
            work = self.out / "work" / uuid.uuid4().hex
            work.mkdir()
            temp = work / items[0]["path"].name
            started = time.monotonic()
            print(
                "REBUILD_VERIFY",
                items[0]["path"].relative_to(self.root),
                "copies",
                len(items),
                flush=True,
            )
            build(source, temp, (self.root / item["binary"]).read_bytes(), **item["options"])
            for item in items:
                header = gzip_header(item["path"])
                patch_header(temp, header)
                expected = sha(item["path"])
                if sha(temp) != expected:
                    self.kept.append(
                        dict(
                            path=str(item["path"]),
                            reason="recreated gzip differs; original preserved",
                        )
                    )
                    print("KEPT: exact reproduction differs", item["path"], flush=True)
                    continue
                recipe = dict(
                    kind="stream_target",
                    base=str(source.relative_to(self.root)),
                    base_sha256=item["base_sha"],
                    binary=item["binary"],
                    options=item["options"],
                    builder=str(builder.relative_to(self.root)),
                    builder_sha256=sha(builder),
                    gzip_header_hex=header.hex(),
                    python=sys.version,
                    zlib=zlib.ZLIB_VERSION,
                )
                self.retire(item["path"], recipe, expected)
            temp.unlink()
            work.rmdir()
            print("GROUP_VERIFIED_SECONDS", round(time.monotonic() - started, 2), flush=True)

    def test_scratch(self):
        folder = self.root / "data/local-unit-checks"
        self.check()
        self.guard.safe(folder)
        if any(p.is_relative_to(folder) for p in self.guard.pins):
            raise ValueError("A scratch fixture became protected")
        save(
            self.out / "TEST_FIXTURE_RETIREMENT.json",
            dict(
                root=str(folder),
                state="reviewed_before_delete",
                active_protected_files=0,
                scope="disposable synthetic fixtures only; validation reports retained outside",
            ),
        )
        total = count = 0
        for current, dirs, files in os.walk(folder, topdown=False, followlinks=False):
            for name in files:
                path = Path(current) / name
                try:
                    path = self.guard.safe(path)
                except ValueError:
                    continue
                if count % 500 == 0:
                    self.check()
                total += path.stat().st_size
                path.unlink()
                count += 1
            for name in dirs:
                path = Path(current) / name
                try:
                    self.guard.safe(path).rmdir()
                except (OSError, ValueError):
                    pass
        try:
            folder.rmdir()
        except OSError:
            pass
        save(
            self.out / "TEST_FIXTURE_RETIREMENT.json",
            dict(
                root=str(folder),
                files=count,
                bytes=total,
                scope="disposable synthetic unit-test fixtures; no scientific results",
                regenerate="python -B -m pytest tools/route_screen -q --basetemp=data/local-unit-checks/NEW_ID",
                validation_reports="retained outside fixtures beside sealed plans",
            ),
        )
        self.deleted_bytes += total
        print("TEST_FIXTURES_REMOVED", count, round(total / 1024**3, 3), "GiB", flush=True)

    def fixture_packages(self):
        parent = self.root / "data/qemu-connection-repair-20261017"
        for folder in sorted(parent.glob("pytest-*")):
            for path in folder.rglob("*.deb"):
                if "compiler-cache" not in path.parts:
                    continue
                try:
                    self.guard.safe(path)
                except ValueError:
                    continue
                data = path.read_bytes()
                if len(data) > 100 * BLOCK:
                    continue
                blob = self.blob(data)
                self.retire(
                    path,
                    dict(kind="copy", source=blob, source_sha256=hashlib.sha256(data).hexdigest()),
                    hashlib.sha256(data).hexdigest(),
                )

    def old_base_duplicate(self):
        old = self.root / "data/nim-local-linux/paper-rich-v1/assets/base.cpio.gz"
        keep = self.root / "data/nim-local-linux/paper-rich-v2/assets/base.cpio.gz"
        self.guard.safe(old)
        expected = sha(old)
        if expected == sha(keep):
            self.retire(
                old,
                dict(kind="copy", source=str(keep.relative_to(self.root)), source_sha256=expected),
                expected,
            )
        else:
            self.kept.append(
                dict(path=str(old), reason="old environment is distinct; keep exact snapshot")
            )


def restore(record, root):
    rec = load(record)
    recipe = rec["recipe"]
    output = root / rec["original"]
    if output.exists():
        raise ValueError("Refuse to overwrite existing file")
    if not output.resolve().is_relative_to(root.resolve()):
        raise ValueError("Outside restore root")
    output.parent.mkdir(parents=True, exist_ok=True)
    if recipe["kind"] == "stream_target":
        base = root / recipe["base"]
        builder = root / recipe["builder"]
        if sha(base) != recipe["base_sha256"] or sha(builder) != recipe["builder_sha256"]:
            raise ValueError("Retained reconstruction input changed")
        ns = {}
        exec(compile(builder.read_text(encoding="utf-8"), str(builder), "exec"), ns)
        ns["stream_target_image"](
            base, output, (root / recipe["binary"]).read_bytes(), **recipe["options"]
        )
        patch_header(output, bytes.fromhex(recipe["gzip_header_hex"]))
    elif recipe["kind"] == "concat":
        base = root / recipe["base"]
        if sha(base) != recipe["base_sha256"]:
            raise ValueError("Retained base changed")
        with output.open("xb") as dst:
            for part in [base, root / recipe["payload"]]:
                with part.open("rb") as src:
                    shutil.copyfileobj(src, dst, BLOCK)
    elif recipe["kind"] == "copy":
        src = root / recipe["source"]
        if sha(src) != recipe["source_sha256"]:
            raise ValueError("Archived source changed")
        with src.open("rb") as inp, output.open("xb") as out:
            shutil.copyfileobj(inp, out, BLOCK)
    else:
        raise ValueError("Unknown recipe")
    if sha(output) != rec["sha256"]:
        raise ValueError("Restored SHA256 differs; do not use this image")
    print("RESTORED_AND_VERIFIED", output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--restore", type=Path)
    parser.add_argument("--root", type=Path, default=Path("D:/Comsec/Project"))
    args = parser.parse_args()
    root = args.root.resolve()
    if args.restore:
        return restore(args.restore, root)
    if not args.execute:
        parser.error("--execute required for authorized retirement")
    if os.name == "nt":
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.GetCurrentProcess.restype = ctypes.c_void_p
        api.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        api.SetPriorityClass.restype = ctypes.c_int
        if not api.SetPriorityClass(api.GetCurrentProcess(), 0x4000):
            raise OSError(ctypes.get_last_error(), "Cannot lower cleanup priority")
    cleanup = Retirement(root)
    try:
        cleanup.diagnostic_images()
        cleanup.test_scratch()
        cleanup.old_images()
        cleanup.fixture_packages()
        cleanup.old_base_duplicate()
        cleanup.check()
        for path, expected in cleanup.plan["protected_sha256"].items():
            if Path(path).is_relative_to(root) and sha(path) != expected:
                raise RuntimeError("Protected file changed: " + path)
        cleanup.receipt("completed_protected_project_hashes_verified")
    except BaseException:
        cleanup.receipt("stopped_preserve_remaining_files")
        raise
    print("COMPLETE", cleanup.out, flush=True)


if __name__ == "__main__":
    main()
