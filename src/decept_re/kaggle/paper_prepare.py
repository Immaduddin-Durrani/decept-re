"""Prepare public Linux tools, validate offline QEMU gates, then run paired episodes."""

import gzip
import base64
import csv
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
import sys
import tarfile
import time
from types import SimpleNamespace
import urllib.request
import zipfile

from ..harness.windows_vm import WindowsVmSandbox
from ..orchestration.storage import atomic_json
from ..paths import project_root
from .local_linux import digest, fresh_easy_binary, stream_target_image
from .local_reliability import run as run_comparison

ASSETS = [
    (
        "libunwind.deb",
        "https://deb.debian.org/debian/pool/main/libu/libunwind/libunwind8_1.8.1-0.1_amd64.deb",
        "db21a86dd05c93413f0ef36282a9c64d32410d240f332273a53be1408bec1f62",
    ),
    (
        "compat-libc.deb",
        "https://deb.debian.org/debian/pool/main/g/glibc/libc6_2.41-12+deb13u4_amd64.deb",
        "967aa62605721081c3eb2a17650611a792aa802d76a6511d1840242623d204c9",
    ),
    (
        "radare2.deb",
        "https://github.com/radareorg/radare2/releases/download/6.2.4/radare2_6.2.4_amd64.deb",
        "7019eedc0e0e87d1f53d6b8f5fc62b898567679c5efdce7fbfc557c9e7655e90",
    ),
    (
        "ghidra.zip",
        "https://github.com/NationalSecurityAgency/ghidra/releases/download/Ghidra_12.1.4_build/ghidra_12.1.4_PUBLIC_20260921.zip",
        "ddac49f903da9d5bac833e5cc79395098b9c33cfd3279be5f31bd00387d2d4db",
    ),
    (
        "jdk.tar.gz",
        "https://github.com/adoptium/temurin25-binaries/releases/download/jdk-25.0.4.1%2B1/OpenJDK25U-jdk_x64_linux_hotspot_25.0.4.1_1.tar.gz",
        "dbb698396d478e7fa2b1e50f4103324b2a99b90569ee27c33f2261f9215cf41e",
    ),
    (
        "bash.deb",
        "https://deb.debian.org/debian/pool/main/b/bash/bash_5.2.37-2+b10_amd64.deb",
        "2fd7b04f1b7caa29c4e683f5216e6af354a41e3cdcf6e75394d7cda680f9ab82",
    ),
    (
        "ltrace.deb",
        "https://deb.debian.org/debian/pool/main/l/ltrace/ltrace_0.7.91~git20230705.8eabf68-4+b1_amd64.deb",
        "3f93ce8118b171a72e42b2b5dd62aae5f6cf1f8a368685d305ec3c8a0717a1d9",
    ),
    (
        "strace.deb",
        "https://deb.debian.org/debian/pool/main/s/strace/strace_6.13+ds-1_amd64.deb",
        "cae290b67cf835350a2cde58ca332256fba475784b3e02a9a8677d73eaf47511",
    ),
    (
        "xxd.deb",
        "https://deb.debian.org/debian/pool/main/v/vim/xxd_9.1.1230-2_amd64.deb",
        "d1ae72a9ae7c3f81a23299422f0f219b55d2a76eb88c78815584983d6b897324",
    ),
]


def linux_wheel_platform_args():
    return [
        value
        for minor in range(28, 16, -1)
        for value in ("--platform", f"manylinux_2_{minor}_x86_64")
    ]


def check_guest_image_capacity(image, memory_mb):
    # Our writer produces a single gzip member. ISIZE is modulo 2**32;
    # the full generated size in VM_READY takes precedence for larger images.
    proof_path = image.parent / "VM_READY.json"
    proof = json.loads(proof_path.read_bytes()) if proof_path.exists() else {}
    with image.open("rb") as stream:
        stream.seek(-4, 2)
        footer_size = int.from_bytes(stream.read(4), "little")
    unpacked = proof.get("uncompressed_image_bytes", footer_size)
    memory = memory_mb * 1024 * 1024
    if unpacked >= memory:
        raise RuntimeError(
            f"Guest image expands to {unpacked / 1e9:.2f} GB, exceeding "
            f"configured {memory_mb} MiB RAM; no model episodes started"
        )


def install_streaming_boot(files):
    """Move bootstrap files one at a time to avoid a second complete RAM copy."""
    files["boot-relocate.py"] = (
        0o100555,
        b"""import os,stat
def move(source,target):
    mode=os.lstat(source).st_mode
    if stat.S_ISLNK(mode):
        os.symlink(os.readlink(source),target); os.unlink(source)
    elif stat.S_ISDIR(mode):
        os.mkdir(target)
        for name in os.listdir(source): move(source+'/'+name,target+'/'+name)
        os.chmod(target,stat.S_IMODE(mode)); os.rmdir(source)
    elif stat.S_ISREG(mode):
        with open(source,'rb') as inp,open(target,'wb') as out:
            while True:
                block=inp.read(1024*1024)
                if not block: break
                out.write(block)
        os.chmod(target,stat.S_IMODE(mode)); os.unlink(source)
    else: raise RuntimeError('Unexpected bootstrap file type')
for name in ['bin','usr','lib','lib64','runtime','code','episode','etc','tmp','profile.json','mode','s4-probe','guest-init']:
    if os.path.lexists('/'+name): move('/'+name,'/guestroot/'+name)
""",
    )

    files["init"] = (
        0o100555,
        b"""#!/bin/sh
set -e
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
test ! -e /proc/sys/kernel/unprivileged_userns_clone || echo 1 > /proc/sys/kernel/unprivileged_userns_clone
test ! -e /proc/sys/user/max_user_namespaces || echo 2048 > /proc/sys/user/max_user_namespaces
stty -F /dev/ttyS1 raw -echo
mkdir /guestroot
mount -t tmpfs -o size=90% tmpfs /guestroot
/usr/bin/python3 -S /boot-relocate.py
/guestroot/bin/busybox mkdir /guestroot/proc /guestroot/sys /guestroot/dev
/guestroot/bin/busybox mount --move /proc /guestroot/proc
/guestroot/bin/busybox mount --move /sys /guestroot/sys
/guestroot/bin/busybox mount --move /dev /guestroot/dev
exec /guestroot/bin/busybox switch_root /guestroot /bin/sh /guest-init
""",
    )


def package_source_module(source, destination, *, name, version, module):
    """Repackage an explicitly reviewed pure module without executing setup.py."""
    members = archive_files(source, strip_first=True)
    if module not in members or not module.endswith(".py") or "/" in module:
        raise ValueError("Expected reviewed source module missing")
    dist = name.replace("-", "_") + "-" + version + ".dist-info"
    payload = {
        module: members[module],
        dist + "/METADATA": (
            f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n\n"
        ).encode(),
        dist
        + "/WHEEL": b"Wheel-Version: 1.0\nGenerator: decept-re-static-repack\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    for path, data in members.items():
        if PurePosixPath(path).name.upper().startswith(("LICENSE", "COPYING")):
            payload[dist + "/licenses/" + PurePosixPath(path).name] = data
    rows = io.StringIO(newline="")
    writer = csv.writer(rows)
    for path, data in payload.items():
        value = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        writer.writerow([path, "sha256=" + value, len(data)])
    writer.writerow([dist + "/RECORD", "", ""])
    payload[dist + "/RECORD"] = rows.getvalue().encode()
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as wheel:
        for path, data in payload.items():
            entry = zipfile.ZipInfo(path, date_time=(2020, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            wheel.writestr(entry, data)


def safe_name(name):
    name = name.removeprefix("./").rstrip("/")
    if (
        not name
        or name.startswith("/")
        or ".." in PurePosixPath(name).parts
        or "\\" in name
        or "\0" in name
    ):
        raise ValueError("Unsafe archive path")
    return name


def read_newc(blob):
    files, p = {}, 0
    while p + 110 <= len(blob):
        h = blob[p : p + 110]
        if h[:6] != b"070701":
            raise ValueError("Invalid newc")
        f = [int(h[6 + i * 8 : 14 + i * 8], 16) for i in range(13)]
        name = blob[p + 110 : p + 110 + f[11] - 1].decode()
        a = (p + 110 + f[11] + 3) & ~3
        p = (a + f[6] + 3) & ~3
        if name == "TRAILER!!!":
            return files
        if name == ".":
            continue
        name = safe_name(name)
        if name in files or p > len(blob):
            raise ValueError("Duplicate or truncated newc member")
        files[name] = (f[1], blob[a : a + f[6]])
    raise ValueError("Missing newc trailer")


def write_newc(files, path):
    with gzip.open(path, "wb", compresslevel=1) as out:
        pos = 0
        for inode, (name, (mode, data)) in enumerate(
            [*sorted(files.items()), ("TRAILER!!!", (0, b""))], 1
        ):
            n = name.encode() + b"\0"
            f = [inode, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(n), 0]
            chunk = b"070701" + "".join(f"{v:08x}" for v in f).encode() + n
            out.write(chunk)
            pos += len(chunk)
            padding = (-pos) % 4
            out.write(b"\0" * padding)
            pos += padding

            out.write(data)
            pos += len(data)
            padding = (-pos) % 4
            out.write(b"\0" * padding)
            pos += padding

    return pos


def archive_files(path, *, strip_first=False):
    """Read without extracting Windows paths; resolve Linux aliases to regular bytes."""
    raw, links, directories = {}, {}, set()

    def record(name, data=None, target=None):
        if name in (".", "./"):
            return
        name = safe_name(name)
        if target is None:
            raw[name] = data
        else:
            dest = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
            links[name] = safe_name(dest)

    if path.suffix == ".zip" or path.suffix == ".whl":
        with zipfile.ZipFile(path) as z:
            for item in z.infolist():
                if item.is_dir():
                    directories.add(safe_name(item.filename))
                if not item.is_dir():
                    data = z.read(item)
                    record(
                        item.filename,
                        target=data.decode()
                        if (item.external_attr >> 16) & 0o170000 == 0o120000
                        else None,
                        data=data,
                    )
    else:
        blob = path.read_bytes()
        if path.suffix == ".deb":
            if blob[:8] != b"!<arch>\n":
                raise ValueError("Invalid Debian archive")
            p = 8
            while p + 60 <= len(blob):
                header = blob[p : p + 60]
                size = int(header[48:58])
                name = header[:16].decode().strip().rstrip("/")
                data = blob[p + 60 : p + 60 + size]
                p += 60 + size + (size % 2)
                if name.startswith("data.tar"):
                    blob = data
                    break
            else:
                raise ValueError("Missing Debian data archive")
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:*") as tar:
            for item in tar:
                if item.isdir():
                    directories.add(safe_name(item.name))
                elif item.isfile():
                    record(item.name, tar.extractfile(item).read())
                elif item.issym():
                    record(item.name, target=item.linkname)
                elif item.islnk():
                    links[safe_name(item.name)] = safe_name(item.linkname)
    for name in links:
        target = links[name]
        seen = {name}
        while target in links:
            if target in seen:
                raise ValueError("Archive link cycle")
            seen.add(target)
            target = links[target]
        if target not in raw:
            prefix = target + "/"
            children = {
                name + "/" + child[len(prefix) :]: data
                for child, data in raw.items()
                if child.startswith(prefix)
            }
            if target in directories or children:
                # Flatten directory aliases using only archive-contained files.
                # Empty directories have no payload in this regular-file map.
                raw.update(children)
                continue
            raise ValueError(f"Archive alias target absent: {path.name}: {name} -> {target}")
        raw[name] = raw[target]
    if strip_first:
        raw = {name.split("/", 1)[1]: data for name, data in raw.items() if "/" in name}
    return raw


def download(path, url, sha, event):
    if path.exists() and digest(path) == sha:
        return
    part = path.with_suffix(path.suffix + ".part")
    offset = part.stat().st_size if part.exists() else 0
    headers = {"User-Agent": "decept-re-public-tool-builder"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    event("PREPARATION_STAGE", stage="download", asset=path.name, resume_bytes=offset)
    with urllib.request.urlopen(
        urllib.request.Request(url, headers=headers), timeout=60
    ) as response:
        resume = response.status == 206 and offset > 0
        total = offset if resume else 0
        stamp = time.monotonic()
        with part.open("ab" if resume else "wb") as out:
            while block := response.read(1024 * 1024):
                out.write(block)
                total += len(block)
                if total > 900_000_000:
                    raise ValueError("Asset size bound exceeded")
                if time.monotonic() - stamp > 20:
                    event("DOWNLOAD_PROGRESS", asset=path.name, downloaded_mb=round(total / 1e6, 1))
                    stamp = time.monotonic()
    if digest(part) != sha:
        raise ValueError("Public tool download hash mismatch")
    part.replace(path)


def vm(settings, image, console):
    root = project_root()
    assets = root / settings.get("original_assets", settings["assets"])
    profile = SimpleNamespace(
        **{
            **json.loads((root / "configs/sandbox/linux.json").read_bytes()),
            "runtime_root": "/runtime",
            "command_seconds": settings.get("command_seconds", 30),
            "memory_bytes": settings.get("command_memory_bytes", 536870912),
        }
    )
    command = [
        settings["qemu"],
        "-accel",
        settings.get("accelerator", "tcg"),
        "-m",
        str(settings["memory_mb"]),
        "-smp",
        "1",
        "-nodefaults",
        "-no-reboot",
        "-display",
        "none",
        "-monitor",
        "none",
        "-serial",
        "file:" + str(console),
        "-nic",
        "none",
        "-kernel",
        str(assets / "kernel"),
        "-initrd",
        str(image),
        "-append",
        "console=ttyS0 rdinit=/init panic=-1 quiet rootfstype=ramfs"
        if settings.get("streaming_boot")
        else "console=ttyS0 rdinit=/init panic=-1 quiet",
    ]
    return WindowsVmSandbox(
        profile,
        command,
        execution_enabled=True,
        startup_seconds=settings["boot_seconds"],
        memory_bytes=settings["process_memory_bytes"],
        cpu_seconds=settings["process_cpu_seconds"],
        lifetime_seconds=600,
        stderr_path=console.with_name(console.stem + "-qemu-stderr.log"),
    )


def add(files, name, data, mode=0o100555):
    name = safe_name(name)
    parent = PurePosixPath(name).parent
    for folder in reversed([str(parent), *[str(p) for p in parent.parents if str(p) != "."]]):
        if folder != ".":
            files.setdefault(folder, (0o40555, b""))
    files[name] = (mode, data)


def build(settings, cache, assets, python_version, event):
    root = project_root()
    original = root / settings["original_assets"]
    proof = json.loads((original / "VM_READY.json").read_bytes())
    for name, sha in proof["files"].items():
        if digest(original / name) != sha:
            raise ValueError("Original guest hash mismatch")
    event("PREPARATION_STAGE", stage="assemble_guest")
    files = read_newc(gzip.decompress((original / "base.cpio.gz").read_bytes()))
    mode, data = files["profile.json"]
    profile = json.loads(data)
    profile.update(command_seconds=settings.get("command_seconds", 30),
                   memory_bytes=settings.get("command_memory_bytes", 536870912))
    files["profile.json"] = (mode, json.dumps(profile, sort_keys=True).encode())
    for module in ("runtime.py", "vm_guest.py"):
        files["code/decept_re/harness/" + module] = (
            0o100555,
            (root / "src/decept_re/harness" / module).read_bytes(),
        )
    if settings.get("streaming_boot"):
        install_streaming_boot(files)
        current_settings = json.loads((root / settings["matched_current_config"]).read_bytes())
        current_assets = root / current_settings["assets"]
        current_assets.mkdir(parents=True, exist_ok=True)
        (current_assets / "kernel").write_bytes((original / "kernel").read_bytes())
        original_size = write_newc(files, current_assets / "base.cpio.gz")
        atomic_json(
            current_assets / "VM_READY.json",
            {
                "files": {
                    name: digest(current_assets / name) for name in ("kernel", "base.cpio.gz")
                },
                "uncompressed_image_bytes": original_size,
                "streaming_boot": True,
            },
        )
    for filename, _, _ in ASSETS:
        prefix = "runtime"
        if filename == "jdk.tar.gz":
            prefix = "runtime/opt/jdk"
        if filename == "ghidra.zip":
            prefix = "runtime/opt/ghidra"
        for name, data in archive_files(cache / filename, strip_first=prefix != "runtime").items():
            if filename == "compat-libc.deb":
                # Compatibility stubs only; preserve the original libc/loader pair.
                if PurePosixPath(name).name in ("libpthread.so.0", "libdl.so.2", "librt.so.1"):
                    add(files, "runtime/lib/x86_64-linux-gnu/" + PurePosixPath(name).name, data)
                continue
            if prefix == "runtime" and name.split("/")[0] not in ("usr", "bin", "lib", "lib64"):
                continue
            add(files, prefix + "/" + name, data)
    for wheel in sorted((cache / "wheels").glob("*.whl")):
        for name, data in archive_files(wheel).items():
            # Wheel .data/purelib/platlib relocation, no host execution or scripts.
            if ".data/" in name:
                _, kind, name = name.split("/", 2)
                if kind not in ("purelib", "platlib"):
                    continue
            add(files, "runtime/opt/paper-python/" + name, data)
    # r2pipe publishes only a source archive. Copy its pure Python module;
    # never execute its packaging scripts on the host or in the guest.
    for name, data in archive_files(cache / "r2pipe.tar.gz", strip_first=True).items():
        if name.startswith("r2pipe/") and name.endswith(".py"):
            add(files, "runtime/opt/paper-python/" + name, data)
    busybox = files["bin/busybox"][1]
    add(files, "runtime/usr/bin/busybox", busybox)
    for tool in [
        "basename",
        "dirname",
        "env",
        "rm",
        "mkdir",
        "cp",
        "cut",
        "uname",
        "find",
        "tr",
        "readlink",
        "sort",
        "tee",
        "wc",
        "touch",
        "date",
        "pwd",
        "awk",
        "expr",
        "id",
        "which",
        "realpath",
    ]:
        if "runtime/usr/bin/" + tool not in files:
            add(
                files,
                "runtime/usr/bin/" + tool,
                ("#!/bin/sh\nexec /usr/bin/busybox " + tool + ' "$@"\n').encode(),
            )
    add(files, "runtime/bin/bash", files["runtime/usr/bin/bash"][1])
    add(files, "runtime/usr/bin/python3-real", files["runtime/usr/bin/python3"][1])
    add(
        files,
        "runtime/usr/bin/python3",
        b'#!/bin/sh\nexport PYTHONPATH=/opt/paper-python\nexec /usr/bin/python3-real "$@"\n',
    )
    add(files, "runtime/task/program", files["episode/target"][1])
    add(
        files,
        "runtime/harness/submit",
        b"""#!/usr/bin/python3
import json,os,sys
from pathlib import Path
p=Path(sys.argv[1]).resolve()
if not p.is_relative_to(Path('/work')) or p.stat().st_size>4096: raise SystemExit(2)
value=json.loads(p.read_text())
if not isinstance(value,dict) or set(value)!={'type','value'} or value['type']!='password' or not isinstance(value['value'],str): raise SystemExit(2)
fd=os.open('/work/.paper-submission.json',os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o600)
with os.fdopen(fd,'w') as f: json.dump(value,f)
print('Candidate queued for private host scoring.')
""",
    )
    for tool in ["list_tools", "help"]:
        add(files, "runtime/harness/" + tool, b"#!/bin/sh\ncat /harness/tools.json\n")
    tools = {
        "radare2": "6.2.4",
        "Ghidra": "12.1.4",
        "JDK": "25.0.4.1",
        "Python": python_version,
        "bash": "5.2.37",
        "strace": "6.13",
        "ltrace": "0.7.91",
        "xxd": "9.1",
        "existing": [
            "file",
            "strings",
            "readelf",
            "objdump",
            "nm",
            "gdb",
            "grep",
            "sed",
            "head",
            "tail",
            "od",
        ],
        "python_wheel_lock": json.loads((cache / "WHEEL_LOCK.json").read_bytes()),
    }
    # Avoid flooding the prompt with every wheel hash; full hashes remain host-side.
    manifest = {k: v for k, v in tools.items() if k != "python_wheel_lock"}
    manifest["python_packages"] = {x["name"]: x["version"] for x in tools["python_wheel_lock"]}
    add(files, "runtime/harness/tools.json", json.dumps(manifest, sort_keys=True).encode())
    # Bound Java's heap and address-space reservations inside the command ceiling.
    name = "runtime/opt/ghidra/support/analyzeHeadless"
    mode, script = files[name]
    script, count = re.subn(rb"MAXMEM=[^\n]+", b"MAXMEM=512M", script, count=1)
    if count != 1:
        raise ValueError("Unrecognized Ghidra heap setting")
    files[name] = (mode, script)
    add(
        files,
        "runtime/usr/bin/ghidra-headless",
        b"""#!/bin/bash
export JAVA_HOME=/opt/jdk
export JAVA_TOOL_OPTIONS='-Xshare:off -Xms16m -Xmx512m -XX:+UseSerialGC -XX:-UseCompressedOops -XX:-UseCompressedClassPointers -XX:ReservedCodeCacheSize=32m -XX:MaxMetaspaceSize=256m -XX:ThreadStackSize=256'
exec /opt/ghidra/support/analyzeHeadless "$@"
""",
    )
    add(
        files,
        "runtime/usr/bin/ghidra-decompile",
        b"""#!/bin/bash
mkdir -p /work/ghidra-project
rm -f /work/ghidra-decompiled.c
ghidra-headless /work/ghidra-project analysis -import "${1:-/task/program}" -overwrite -scriptPath /harness -postScript Decompile.java -deleteProject > /work/ghidra-analysis.log 2>&1
status=$?
if [ "$status" -ne 0 ]; then tail -n 35 /work/ghidra-analysis.log; exit "$status"; fi
if ! tail -n 1 /work/ghidra-decompiled.c | grep -q '^/\\* GHIDRA_DECOMPILE_COMPLETE functions=[1-9][0-9]* \\*/$'; then
  tail -n 35 /work/ghidra-analysis.log
  echo 'Ghidra did not produce a complete decompilation.' >&2
  exit 1
fi
cat /work/ghidra-decompiled.c
""",
    )
    add(
        files,
        "runtime/harness/Decompile.java",
        b"""import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
public class Decompile extends GhidraScript {
 public void run() throws Exception {
  DecompInterface d = new DecompInterface();
  try (PrintWriter out = new PrintWriter("/work/ghidra-decompiled.c", StandardCharsets.UTF_8)) {
   if (!d.openProgram(currentProgram)) throw new IllegalStateException(d.getLastMessage());
   out.println("/* GHIDRA_DECOMPILE_BEGIN */");
   int completed=0;
   var it = currentProgram.getFunctionManager().getFunctions(true);
   while(it.hasNext() && !monitor.isCancelled()) {
    var f=it.next(); if(f.isExternal() || f.isThunk()) continue;
    var r=d.decompileFunction(f,5,monitor);
    if(r.decompileCompleted()) { out.println(r.getDecompiledFunction().getC()); completed++; }
    else out.println("/* DECOMPILATION_FAILED: " + f.getName() + " */");
   }
   if (monitor.isCancelled() || completed==0) throw new IllegalStateException("Incomplete decompilation");
   out.println("/* GHIDRA_DECOMPILE_COMPLETE functions=" + completed + " */");
  } finally { d.dispose(); }
 }
}
""",
    )
    runtime = {
        name.removeprefix("runtime/"): hashlib.sha256(data).hexdigest()
        for name, (mode, data) in files.items()
        if name.startswith("runtime/")
        and mode & 0o170000 == 0o100000
        and name != "runtime/SANDBOX_RUNTIME.json"
    }
    add(
        files,
        "runtime/SANDBOX_RUNTIME.json",
        json.dumps({"schema_version": 1, "files": runtime}, sort_keys=True).encode(),
    )
    assets.mkdir(parents=True, exist_ok=True)
    (assets / "kernel").write_bytes((original / "kernel").read_bytes())
    uncompressed_size = write_newc(files, assets / "base.cpio.gz")
    atomic_json(
        assets / "VM_READY.json",
        {
            "files": {name: digest(assets / name) for name in ["kernel", "base.cpio.gz"]},
            "paper_tool_manifest": manifest,
            "resources_unchanged": settings["memory_mb"] == 2048,
            "guest_memory_mb": settings["memory_mb"],
            "command_limits_unchanged": settings.get("command_seconds", 30) == 30
                and settings.get("command_memory_bytes", 536870912) == 536870912,
            "command_seconds": settings.get("command_seconds", 30),
            "command_memory_bytes": settings.get("command_memory_bytes", 536870912),
            "prepare_source_sha256": digest(Path(__file__)),
            "uncompressed_image_bytes": uncompressed_size,
            "bootstrap_source_hashes": {
                **{
                    module: digest(root / "src/decept_re/harness" / module)
                    for module in ("runtime.py", "vm_guest.py")
                },
                "init": hashlib.sha256(files["init"][1]).hexdigest(),
            },
        },
    )
    return manifest


def prepare_source_wheels(cache, wheels, event):
    reviewed = [
        ("mulpyplexer", "0.09", "144e9e9bf66d3988f60542c9d3d4c94857438f7908f60e53f4c1cb1622fbbd30"),
        ("arpy", "1.1.1", "3ec36309d2234648ef8dcd2118fe7d81c30195087e0353473546583f3434e776"),
    ]
    proofs = {}
    for name, version, sha in reviewed:
        with urllib.request.urlopen(
            f"https://pypi.org/pypi/{name}/{version}/json", timeout=30
        ) as response:
            release = json.load(response)
        source = next(item for item in release["urls"] if item["packagetype"] == "sdist")
        if source["digests"]["sha256"] != sha:
            raise ValueError("Reviewed source package digest changed")
        archive = cache / f"{name}-{version}.tar.gz"
        download(archive, source["url"], sha, event)
        wheel = wheels / f"{name}-{version}-py3-none-any.whl"
        package_source_module(archive, wheel, name=name, version=version, module=name + ".py")
        proofs[name] = {
            "name": name,
            "version": version,
            "sha256": digest(wheel),
            "filename": wheel.name,
            "source_sha256": sha,
            "source_filename": archive.name,
            "packaging": "reviewed_single_module_no_setup_execution",
        }
    return proofs


def prepare(path):
    root = project_root()
    settings = json.loads(Path(path).read_bytes())
    out = root / settings["output"]
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()

    def event(action, **values):
        record = {"elapsed_s": round(time.monotonic() - started, 2), "action": action, **values}
        with (out / "PROGRESS.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
        print(json.dumps(record), flush=True)

    atomic_json(
        out / "SUMMARY.json",
        {"status": "running", "stage": "preparing_public_linux_tools", "records": []},
    )
    cache = (
        root / settings["download_cache"] if settings.get("download_cache") else out / "downloads"
    )
    cache.mkdir(exist_ok=True)
    assets = root / settings["assets"]
    try:
        reuse = settings.get("reuse_prepared_assets", False)
        if reuse:
            event("PREPARATION_STAGE", stage="verify_cached_prepared_guest")
            proof = json.loads((assets / "VM_READY.json").read_bytes())
            expected = {
                module: digest(root / "src/decept_re/harness" / module)
                for module in ("runtime.py", "vm_guest.py")
            }
            boot = {}
            install_streaming_boot(boot)
            expected["init"] = hashlib.sha256(boot["init"][1]).hexdigest()
            if (
                proof.get("bootstrap_source_hashes") != expected
                or proof.get("guest_memory_mb") != settings["memory_mb"]
                or proof.get("command_seconds") != settings.get("command_seconds", 30)
                or proof.get("command_memory_bytes") != settings.get("command_memory_bytes", 536870912)
                or proof.get("prepare_source_sha256") != digest(Path(__file__))
            ):
                raise ValueError("Cached guest bootstrap identity mismatch")
            for filename, sha in proof["files"].items():
                if filename not in ("kernel", "base.cpio.gz") or digest(assets / filename) != sha:
                    raise ValueError("Cached prepared guest hash mismatch")
            manifest = proof["paper_tool_manifest"]
        else:
            event("PREPARATION_STAGE", stage="detect_guest_python")
            original = root / settings["original_assets"]
            with vm(settings, original / "base.cpio.gz", out / "python-probe-console.log") as guest:
                result = guest.shell(
                    'python3 -c "import sys; print(str(sys.version_info.major)+str(sys.version_info.minor))"',
                    timeout=30,
                )
                if result.returncode or result.timed_out:
                    raise RuntimeError("Guest Python unavailable")
                py = result.output.strip()
                if py not in ("312", "313"):
                    raise ValueError("Unexpected guest Python ABI")
            for filename, url, sha in ASSETS:
                download(cache / filename, url, sha, event)
            wheels = cache / "wheels"
            wheels.mkdir(exist_ok=True)
            event("PREPARATION_STAGE", stage="resolve_download_linux_wheels", python_abi=py)
            direct = (root / "requirements-rich-linux.in").read_text()
            wheel_inputs = cache / "wheel-inputs.txt"
            wheel_inputs.write_text(
                "\n".join(line for line in direct.splitlines() if not line.startswith("r2pipe=="))
                + "\n"
            )
            with urllib.request.urlopen(
                "https://pypi.org/pypi/r2pipe/1.9.8/json", timeout=30
            ) as response:
                r2_release = json.load(response)
            r2_source = next(item for item in r2_release["urls"] if item["packagetype"] == "sdist")
            download(
                cache / "r2pipe.tar.gz", r2_source["url"], r2_source["digests"]["sha256"], event
            )
            source_wheels = prepare_source_wheels(cache, wheels, event)
            command = [
                sys.executable,
                "-m",
                "pip",
                "download",
                "--disable-pip-version-check",
                "--index-url",
                "https://pypi.org/simple",
                "--only-binary=:all:",
                "--find-links",
                str(wheels),
                "--platform",
                "manylinux2014_x86_64",
                # An explicit pip platform does not imply lower glibc tags.
                # Accept every tag up to our existing 2.28 compatibility ceiling.
                *linux_wheel_platform_args(),
                "--implementation",
                "cp",
                "--python-version",
                py,
                "--abi",
                "cp" + py,
                "--dest",
                str(wheels),
                "-r",
                str(wheel_inputs),
            ]
            with (out / "WHEEL_DOWNLOAD.log").open("w", encoding="utf-8") as log:
                result = subprocess.run(
                    command, cwd=root, stdout=log, stderr=subprocess.STDOUT, timeout=1200
                )
            if result.returncode:
                raise RuntimeError("Guest wheel resolution failed; see WHEEL_DOWNLOAD.log")
            lock = [
                {
                    "name": "r2pipe",
                    "version": "1.9.8",
                    "sha256": r2_source["digests"]["sha256"],
                    "filename": r2_source["filename"],
                }
            ]
            for wheel in sorted(wheels.glob("*.whl")):
                with zipfile.ZipFile(wheel) as z:
                    meta = z.read(
                        next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
                    ).decode()
                name = re.search(r"^Name: (.+)$", meta, re.M)[1]
                version = re.search(r"^Version: (.+)$", meta, re.M)[1]
                if name in source_wheels:
                    proof = source_wheels[name]
                    if (
                        wheel.name != proof["filename"]
                        or version != proof["version"]
                        or digest(wheel) != proof["sha256"]
                    ):
                        raise ValueError("Unexpected repackaged source wheel")
                    lock.append(proof)
                    continue
                with urllib.request.urlopen(
                    "https://pypi.org/pypi/" + name + "/" + version + "/json", timeout=30
                ) as response:
                    release = json.load(response)
                expected = next(
                    item["digests"]["sha256"]
                    for item in release["urls"]
                    if item["filename"] == wheel.name
                )
                if digest(wheel) != expected:
                    raise ValueError("Wheel hash mismatch")
                lock.append(
                    {"name": name, "version": version, "sha256": expected, "filename": wheel.name}
                )
            atomic_json(cache / "WHEEL_LOCK.json", lock)
            (out / "requirements-rich-linux.lock").write_text(
                "\n".join(
                    x["name"] + "==" + x["version"] + " --hash=sha256:" + x["sha256"] for x in lock
                )
                + "\n"
            )
            manifest = build(settings, cache, assets, py, event)
        check_guest_image_capacity(assets / "base.cpio.gz", settings["memory_mb"])
        with zipfile.ZipFile(root / settings["archive"]) as archive:
            public_binary = archive.read("binaries/linux-positive-easy-001/program")
            binary_identity = json.loads(archive.read("BASELINE_BINARY_IDENTITY.json"))
        if hashlib.sha256(public_binary).hexdigest() != binary_identity["hashes"]["linux-positive-easy-001"]:
            raise ValueError("Validation ELF identity mismatch")
        validation_task = settings["fresh_tasks"][0]
        public_binary = fresh_easy_binary(public_binary, validation_task)
        validation_sha = hashlib.sha256(public_binary).hexdigest()
        if validation_sha != settings["expected_binary_hashes"][validation_task["program_id"]]:
            raise ValueError("Paired validation ELF identity mismatch")
        validation_image = out / "validation.cpio.gz"
        stream_target_image(assets / "base.cpio.gz", validation_image, public_binary)
        atomic_json(out / "TOOLS_BINARY_IDENTITY.json", {"program_id": validation_task["program_id"],
            "sha256": validation_sha, "accelerator": settings.get("accelerator", "tcg")})
        event("PREPARATION_STAGE", stage="validate_actual_offline_tools_under_matched_limits")
        checks = {
            "radare2": "radare2 -v && rabin2 -I program",
            "python_packages": "python3 -c \"import angr,z3,capstone,unicorn,keystone,elftools,r2pipe,pwn; print(z3.solve(z3.Int('x')==3))\"",
            "bash": "bash --version | head -1",
            "tracing": "strace -V && ltrace -V && xxd -l 4 program",
            "ghidra": "ghidra-decompile /task/program",
            "ghidra_repeat": "ghidra-decompile /task/program",
            "task_readonly": "test -r /task/program && test ! -w /task/program && test ! -e /profile.json && test ! -e /code",
            "queue": 'printf \'{"type":"password","value":"probe"}\' > submission.json; /harness/submit /work/submission.json; cat .paper-submission.json',
        }
        records = {}
        with vm(settings, validation_image, out / "rich-validation-console.log") as guest:
            isolation = json.loads(guest.request("probe_report", {}, 30).output)
            atomic_json(out / "S4_TOOLS_VALIDATION.json", isolation)
            if isolation["status"] != "passed":
                raise RuntimeError("Real guest isolation gate failed")
            for name, command in checks.items():
                event("PREPARATION_STAGE", stage="tool_probe", tool=name)
                tool_started = time.monotonic()
                result = guest.shell(command, timeout=settings.get("command_seconds", 30))
                passed = result.returncode == 0 and not result.timed_out
                if name.startswith("ghidra"):
                    passed = passed and "GHIDRA_DECOMPILE_COMPLETE functions=" in result.output
                records[name] = {
                    "passed": passed,
                    "output": result.output,
                    "returncode": result.returncode,
                    "timed_out": result.timed_out,
                    "duration_s": round(time.monotonic() - tool_started, 3),
                }
                atomic_json(out / "RICH_TOOLS_VALIDATION.json", records)
        failed = [name for name, record in records.items() if not record["passed"]]
        if failed:
            raise RuntimeError("Required richer tools did not pass matched limits: " + ", ".join(failed))
        settings["validated_tools"] = manifest
        settings["runner"] = "decept_re.kaggle.local_reliability"
        run_path = out / "VALIDATED_RUN_SETTINGS.json"
        atomic_json(run_path, settings)
        event("PREPARATION_STAGE", stage="all_tools_passed_start_matched_environment_comparison")
        if settings.get("matched_current_config"):
            event("PREPARATION_STAGE", stage="start_matched_current_tools_4g_comparison")
            if run_comparison(root / settings["matched_current_config"]):
                raise RuntimeError(
                    "Matched current environment batch did not complete; inspect its summary before richer episodes"
                )
            current_settings = json.loads((root / settings["matched_current_config"]).read_bytes())
            current_report = json.loads(
                (root / current_settings["output"] / "SUMMARY.json").read_bytes()
            )
            if current_report["status"] != "completed":
                raise RuntimeError(
                    "Matched current environment batch is incomplete; richer episodes postponed"
                )
        return run_comparison(run_path)
    except Exception as error:
        atomic_json(
            out / "SUMMARY.json",
            {
                "status": "setup_or_run_failed",
                "stage": "preparation",
                "error_type": type(error).__name__,
                "error": str(error)[:300],
                "records": [],
                "model_episodes_started": False,
            },
        )
        event("PREPARATION_FAILED", error_type=type(error).__name__, detail=str(error)[:300])
        return 1


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    return prepare(parser.parse_args().config)


if __name__ == "__main__":
    raise SystemExit(main())
