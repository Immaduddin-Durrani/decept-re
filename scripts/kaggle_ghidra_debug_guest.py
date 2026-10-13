"""Diagnostic-only guest probes. Run inside the existing unprivileged sandbox."""

import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
import traceback
import zipfile

BASE_FLAGS = (
    "-Xshare:off -Xms16m -Xmx512m -XX:+UseSerialGC "
    "-XX:-UseCompressedOops -XX:-UseCompressedClassPointers "
    "-XX:ReservedCodeCacheSize=32m -XX:MaxMetaspaceSize=256m "
    "-XX:ThreadStackSize=256"
)
FILES = (
    "/opt/jdk/bin/java",
    "/opt/jdk/bin/javac",
    "/opt/jdk/lib/modules",
    "/opt/jdk/lib/server/libjvm.so",
    "/opt/ghidra/Ghidra/Features/Base/lib/Base.jar",
    "/opt/ghidra/Ghidra/Features/Decompiler/lib/Decompiler.jar",
    "/harness/Decompile.java",
)
TINY = """import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
public class CompileProbe extends GhidraScript {
 public void run() { println("SCRIPT_LOAD_OK"); }
}
"""


def save(path, value):
    path.write_text(json.dumps(value, indent=2, default=str))


def inventory(folder):
    result = {"files": {}, "classes": {}}
    for name in FILES:
        p = Path(name)
        try:
            h = hashlib.sha256()
            with p.open("rb") as f:
                for block in iter(lambda: f.read(1024 * 1024), b""):
                    h.update(block)
            result["files"][name] = {"sha256": h.hexdigest(), "bytes": p.stat().st_size}
        except Exception as e:
            result["files"][name] = {"error": repr(e)}
    for jar, member in [
        (FILES[4], "ghidra/app/script/GhidraScript.class"),
        (FILES[5], "ghidra/app/decompiler/DecompInterface.class"),
    ]:
        try:
            with zipfile.ZipFile(jar) as z:
                blob = z.read(member)  # ZIP CRC validated by Python, independent of Java.
            result["classes"][member] = {
                "sha256": hashlib.sha256(blob).hexdigest(),
                "magic": blob[:4].hex(),
                "major_version": int.from_bytes(blob[6:8], "big"),
                "bytes": len(blob),
                "crc_read_passed": True,
            }
        except Exception as e:
            result["classes"][member] = {"error": repr(e)}
    result["system"] = {
        "uid": os.getuid(),
        "uname": list(os.uname()),
        "environment": {
            k: os.environ.get(k) for k in ("JAVA_HOME", "JAVA_TOOL_OPTIONS", "HOME", "TMPDIR")
        },
    }
    for name in ("/proc/meminfo", "/proc/self/limits", "/proc/self/status"):
        try:
            result["system"][name] = Path(name).read_text()[:20000]
        except OSError as e:
            result["system"][name] = repr(e)
    save(folder / "INTEGRITY.json", result)
    return result


def capture_process(pid, folder, stop):
    """Read only this launch's descendants; no debugger attach or ptrace required."""
    with (folder / "PROCESS.jsonl").open("w") as log:
        while not stop.is_set():
            try:
                processes = {}
                for p in Path("/proc").glob("[0-9]*"):
                    try:
                        status = (p / "status").read_text()
                        ppid = next(
                            int(line.split()[1])
                            for line in status.splitlines()
                            if line.startswith("PPid:")
                        )
                        processes[int(p.name)] = (ppid, p, status)
                    except (OSError, ValueError, StopIteration):
                        continue
                selected = {pid}
                for _ in range(8):
                    selected |= {p for p, (parent, _, _) in processes.items() if parent in selected}
                for current in sorted(selected):
                    if current not in processes:
                        continue
                    _, p, status = processes[current]
                    row = {"time": time.time(), "pid": current, "status": status}
                    for name in ("cmdline", "wchan", "stat", "io"):
                        try:
                            row[name] = (
                                (p / name).read_bytes().decode(errors="replace").replace("\0", " ")
                            )
                        except OSError as e:
                            row[name] = repr(e)
                    log.write(json.dumps(row) + "\n")
                log.flush()
            except Exception:
                log.write(json.dumps({"snapshot_error": traceback.format_exc()}) + "\n")
            stop.wait(30)


def execute(command, env, folder, seconds):
    begin = time.monotonic()
    save(
        folder / "COMMAND.json",
        {
            "argv": command,
            "JAVA_TOOL_OPTIONS": env.get("JAVA_TOOL_OPTIONS"),
            "timeout_s": seconds,
            "started_utc_epoch": time.time(),
        },
    )
    with (folder / "STDOUT_STDERR.log").open("wb") as log:
        child = subprocess.Popen(
            command, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True
        )
        stop = threading.Event()
        thread = threading.Thread(
            target=capture_process, args=(child.pid, folder, stop), daemon=True
        )
        thread.start()
        timed_out = False
        try:
            child.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            # SIGQUIT requests a Java thread dump; descendant identity checked before signalling.
            try:
                for p in Path("/proc").glob("[0-9]*"):
                    try:
                        if (
                            os.getpgid(int(p.name)) == child.pid
                            and b"/opt/jdk/" in (p / "cmdline").read_bytes()
                        ):
                            os.kill(int(p.name), signal.SIGQUIT)
                    except (OSError, ValueError):
                        pass
                time.sleep(2)
            finally:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait(timeout=5)
        finally:
            stop.set()
            thread.join(timeout=2)
    return {
        "returncode": child.returncode,
        "timed_out": timed_out,
        "duration_s": round(time.monotonic() - begin, 3),
        "pid": child.pid,
    }


def bundle(folder):
    """Bounded export, including every truncation/omission in the receipt."""
    records = []
    total = 0
    cap = 16 * 1024 * 1024
    destination = folder.with_suffix(".zip")
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob("*")):
            if (
                not p.is_file()
                or p.is_symlink()
                or p.suffix not in (".log", ".json", ".jsonl", ".java", ".xml", ".0", ".1", ".2")
            ):
                continue
            size = p.stat().st_size
            limit = min(2 * 1024 * 1024, cap - total)
            if limit <= 0:
                records.append({"path": str(p.relative_to(folder)), "omitted": True, "bytes": size})
                continue
            with p.open("rb") as f:
                if size > limit:
                    blob = f.read(limit // 2)
                    f.seek(max(0, size - limit // 2))
                    blob += b"\n[EXPORT TRUNCATION: middle omitted]\n" + f.read(limit // 2)
                else:
                    blob = f.read()
            name = str(p.relative_to(folder))
            z.writestr(name, blob)
            total += len(blob)
            records.append(
                {
                    "path": name,
                    "original_bytes": size,
                    "exported_bytes": len(blob),
                    "truncated": size > limit,
                    "sha256": hashlib.sha256(blob).hexdigest(),
                }
            )
        z.writestr(
            "EXPORT.json",
            json.dumps(
                {"records": records, "raw_cap_bytes": cap, "file_cap_bytes": 2 * 1024 * 1024},
                indent=2,
            ),
        )
    return destination


def main():
    arm, kind, number, cap = sys.argv[1:]
    if arm not in ("fresh-baseline", "original-cache", "fresh-interpreted") or kind not in (
        "script",
        "decompile",
        "compiler",
        "integrity",
    ):
        raise ValueError("Unknown diagnostic")
    folder = Path("/work/debug") / (kind + "-" + number)
    folder.mkdir(parents=True, exist_ok=False)
    result = {"arm": arm, "kind": kind, "repeat": number, "passed": False}
    try:
        if kind == "integrity":
            inventory(folder)
            result["passed"] = True
        else:
            flags = BASE_FLAGS + (" -Xint" if arm == "fresh-interpreted" else "")
            flags += (
                " -XX:ErrorFile=" + str(folder) + "/hs_err_pid%p.log"
                " -Xlog:exceptions=info,class+load=info,class+path=info,verification=info,gc=info,jit+compilation=debug:file="
                + str(folder)
                + "/jvm-%p.log:time,uptime,pid,tid,level,tags:filecount=2,filesize=2M"
            )
            env = os.environ.copy()
            env["JAVA_HOME"] = "/opt/jdk"
            # Direct analyzeHeadless avoids the old headless shell wrapper resetting the flags.
            env["JAVA_TOOL_OPTIONS"] = flags
            if arm != "original-cache":
                for sub in ("home", "settings", "cache", "tmp"):
                    (folder / sub).mkdir()
                env.update(
                    HOME=str(folder / "home"),
                    XDG_CONFIG_HOME=str(folder / "settings"),
                    XDG_CACHE_HOME=str(folder / "cache"),
                    TMPDIR=str(folder / "tmp"),
                )
                env["JAVA_TOOL_OPTIONS"] += (
                    " -Duser.home="
                    + env["HOME"]
                    + " -Dapplication.settingsdir="
                    + env["XDG_CONFIG_HOME"]
                    + " -Dapplication.cachedir="
                    + env["XDG_CACHE_HOME"]
                    + " -Dapplication.tempdir="
                    + env["TMPDIR"]
                    + " -Djava.io.tmpdir="
                    + env["TMPDIR"]
                )
            if kind == "compiler":
                jars = sorted(str(p) for p in Path("/opt/ghidra").rglob("*.jar"))
                (folder / "classes").mkdir()
                command = [
                    "/opt/jdk/bin/javac",
                    "-proc:none",
                    "-XDrawDiagnostics",
                    "-verbose",
                    "-classpath",
                    ":".join(jars),
                    "-d",
                    str(folder / "classes"),
                    "/harness/Decompile.java",
                ]
            else:
                Path("/work/ghidra-project").mkdir(exist_ok=True)
                command = [
                    "/opt/ghidra/support/analyzeHeadless",
                    "/work/ghidra-project",
                    "analysis",
                    "-import",
                    "/task/program",
                    "-readOnly",
                    "-log",
                    str(folder / "APPLICATION.log"),
                    "-scriptlog",
                    str(folder / "SCRIPT.log"),
                ]
                if kind == "script":
                    (folder / "CompileProbe.java").write_text(TINY)
                    script_folder = Path("/work/debug-scripts")
                    script_folder.mkdir(exist_ok=True)
                    script = script_folder / "CompileProbe.java"
                    if not script.exists() or script.read_text() != TINY:
                        script.write_text(TINY)
                    command += [
                        "-noanalysis",
                        "-scriptPath",
                        str(script_folder),
                        "-postScript",
                        "CompileProbe.java",
                    ]
                else:
                    Path("/work/ghidra-decompiled.c").unlink(missing_ok=True)
                    command += ["-scriptPath", "/harness", "-postScript", "Decompile.java"]
            result.update(execute(command, env, folder, int(cap)))
            log = (folder / "STDOUT_STDERR.log").read_text(errors="replace")
            marker = (
                "SCRIPT_LOAD_OK" if kind == "script" else "GHIDRA_DECOMPILE_COMPLETE functions="
            )
            decomp = Path("/work/ghidra-decompiled.c")
            content = (
                decomp.read_text(errors="replace")
                if kind == "decompile" and decomp.exists()
                else log
            )
            if kind == "decompile" and decomp.exists():
                (folder / "DECOMPILED.log").write_text(content)
            result["passed"] = (
                result["returncode"] == 0
                and not result["timed_out"]
                and (kind == "compiler" or marker in content)
            )
            interesting = [
                line
                for line in log.splitlines()
                if any(
                    w in line
                    for w in (
                        "ERROR",
                        "error:",
                        "Exception",
                        "bad class",
                        "invalid for class",
                        "Caused by:",
                        "SIGSEGV",
                    )
                )
            ]
            result["error_excerpt"] = "\n".join(interesting[:24])[:6000]
            if not result["passed"]:
                inventory(folder)
    except Exception:
        result["exception"] = traceback.format_exc()
    save(folder / "RESULT.json", result)
    archive = bundle(folder)
    # Only this compact receipt crosses stdout. Full evidence is exported separately.
    result.update(
        archive=str(archive),
        archive_bytes=archive.stat().st_size,
        archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
    )
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
