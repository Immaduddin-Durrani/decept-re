# Run directly AFTER the completed eight-request error-recovery cell.
REMAINING_GPU_HOURS = None  # Enter CURRENT remaining hours.
APPROVE_VM_DEBUG = False  # Set True when ready.

import base64
import copy
import gzip
import json
import inspect
import re
import shutil
import shlex
import socket
import subprocess
import time
import traceback
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from tqdm.auto import tqdm
from elftools.elf.elffile import ELFFile

needed = [
    "BASE",
    "SOURCE",
    "config",
    "settings",
    "weights",
    "binary",
    "servers",
    "LocalClient",
    "parse_calls",
    "ModelFormatError",
    "request",
    "save",
    "progress",
    "digest",
]
if any(name not in globals() for name in needed):
    raise RuntimeError("Run the previous eight-request diagnostic first in this same session.")
if (
    type(REMAINING_GPU_HOURS) not in (int, float)
    or not 1 <= REMAINING_GPU_HOURS <= 30
    or APPROVE_VM_DEBUG is not True
):
    raise ValueError("Enter fresh GPU hours (at least 1) and set approval True.")

from decept_re.kaggle.snapshot import code_version
from decept_re.kaggle.vm_s4_probe import run as validate_vm
from decept_re.generator.templates import generate_program
from decept_re.orchestration.pilot import pack_image
from decept_re.harness.vm import VmSandbox
from decept_re.serving.recovery import find_input, restore_backend

# Reuse the prior cell's logging/request helpers with a NEW output folder.
START = time.monotonic()
DEADLINE = START + 1200
OUT = Path("/kaggle/working") / (
    "address-execution-debug-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
)
OUT.mkdir()
records, checks, tokens_used = [], [], 0


def remaining(cap):
    available = DEADLINE - time.monotonic() - 15
    if available <= 0:
        raise RuntimeError("Diagnostic time budget reached.")
    return min(cap, available)


def inspect_output(result):
    lines = re.findall(
        r"^\s*(?:0x)?[0-9a-fA-F]{4,}(?:\s+<[^>]*>)?:\s+\S.+$", result.output, re.MULTILINE
    )
    return {
        "returncode": result.returncode,
        "timed_out": result.timed_out,
        "instruction_lines": len(lines),
        "output": result.output,
        "disassembly_observed": result.returncode == 0 and not result.timed_out and len(lines) >= 3,
    }


try:
    try:
        (OUT / "PARENT_HELPERS.txt").write_text(
            "\n\n".join(
                inspect.getsource(globals()[name])
                for name in ("request", "save", "progress", "digest")
            ),
            encoding="utf-8",
        )
    except (OSError, TypeError):
        save(
            "PARENT_HELPERS_NOTE.json",
            {
                "note": "Source extraction unavailable; helpers were retained from the preceding notebook cell."
            },
        )
    history = globals().get("In", [])
    if history:
        (OUT / "DEBUG_CELL.py").write_text(history[-1], encoding="utf-8")
    if code_version(SOURCE) != "89e4d9aa2a0d241f841ba1926783e9efcd9837a2":
        raise RuntimeError("Unexpected source identity.")
    if config.model.model_id != "Qwen/Qwen2.5-Coder-14B-Instruct-GGUF" or not binary.is_file():
        raise RuntimeError("Expected cached 14B backend/model from preceding diagnostic.")
    progress("VERIFY_CACHED_WEIGHTS")
    if (
        not weights.is_file()
        or digest(weights, show=True)
        != "c1e659736d89ac1065fb495330fb824d94001974a4bfa78e7270e43476a8d940"
    ):
        raise RuntimeError("Cached model absent or checksum changed; no download fallback.")
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", 18082)) == 0:
            raise RuntimeError("Port18082 occupied; no existing process will be stopped.")
    free = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
        text=True,
        timeout=10,
    ).splitlines()
    if not free or int(free[0]) < 13500:
        raise RuntimeError("GPU0 needs at least13.5GB free; another model may still be running.")
    vm_settings = json.loads((SOURCE / "configs/kaggle_vm_s4.json").read_bytes())
    profile = json.loads((SOURCE / "configs/sandbox/linux.json").read_bytes())
    hashes = json.loads((BASE / "BUILD_CHECKSUMS.json").read_bytes())
    replays = []
    for line in (BASE / "results.jsonl").read_text().splitlines():
        row = json.loads(line)
        paths = sorted((BASE / "transcripts" / row["episode_id"]).glob("*.jsonl.gz"))
        with gzip.open(paths[-1], "rt", encoding="utf-8") as stream:
            messages = [
                {"role": m["role"], "content": m["content"]} for m in map(json.loads, stream)
            ]
        for i, message in enumerate(messages):
            if (
                message["role"] == "tool"
                and i > 0
                and "disassemble main" in messages[i - 1]["content"]
            ):
                feedback = json.loads(message["content"])
                if feedback.get("returncode") != 1:
                    continue
                program = row["program_id"]
                target = BASE / "corpus/binaries" / program / "B0/program"
                if not target.is_file() or digest(target) != hashes[program + "/B0/program"]:
                    raise RuntimeError("Saved B0 binary absent or checksum changed.")
                with target.open("rb") as stream:
                    elf = ELFFile(stream)
                    entry = elf.header["e_entry"]
                    section = elf.get_section_by_name(".text")
                    end = section["sh_addr"] + section["sh_size"]
                    if not section["sh_addr"] <= entry < end:
                        raise RuntimeError("Unexpected ELF entry address.")
                replays.append(
                    {
                        "program": program,
                        "target": target,
                        "entry": entry,
                        "stop": min(entry + 96, end),
                        "messages": messages[: i + 1],
                    }
                )
                break
    if len(replays) != 2:
        raise RuntimeError("Expected exactly two saved B0 error histories.")
    save(
        "LAUNCH.json",
        {
            "fresh_remaining_hours": REMAINING_GPU_HOURS,
            "asked_at": datetime.now(timezone.utc).isoformat(),
            "approved": True,
            "source_run": str(BASE),
            "diagnostic_budget_minutes": 20,
            "max_model_requests": 4,
            "scope": "Tool execution only, no submissions/private oracle or study outcomes.",
        },
    )
    serving = copy.deepcopy(settings["serving"])
    serving["ports"] = [18082]
    backend = find_input(
        "dac6249f36e13f874d1f2f2074193df43f282ba1b163d2b648f28004a07929cd",
        manifest_sha256=serving["recovery_manifest_sha256"],
    )
    binary = restore_backend(
        backend,
        "dac6249f36e13f874d1f2f2074193df43f282ba1b163d2b648f28004a07929cd",
        OUT / "recovery/backend",
        serving,
    )

    def callback(root, archive, command, sandbox_config, validation):
        images = []
        for replay in replays:
            remaining(60)
            progress("PACK_TARGET_IMAGE", program=replay["program"])
            shutil.copyfile(replay["target"], root / "episode/target")
            (root / "episode/target").chmod(0o555)
            image = OUT / "recovery" / (replay["program"] + ".cpio.gz")
            image.parent.mkdir(parents=True, exist_ok=True)
            images.append((replay, image, pack_image(root, image)))
        serving["startup_timeout_seconds"] = int(remaining(90))
        progress("START_CACHED_MODEL")
        with servers(binary, weights, config.model, serving, OUT, OUT):
            client = LocalClient(18082, config.model, settings["client"])
            with tqdm(total=2, desc="Targets checked", unit="target") as bar:
                for replay, image, expected in images:
                    if digest(image) != expected:
                        raise RuntimeError("VM image checksum changed.")
                    program = replay["program"]
                    vm_command = list(command)
                    vm_command[vm_command.index("-initrd") + 1] = str(image)
                    vm_command[vm_command.index("-serial") + 1] = "file:" + str(
                        OUT / (program + "-VM.log")
                    )
                    vm_command = [
                        "prlimit",
                        f"--as={settings['qemu_address_space_bytes']}",
                        f"--cpu={settings['qemu_cpu_seconds']}",
                        f"--fsize={settings['qemu_file_bytes']}",
                        "--",
                        *vm_command,
                    ]
                    report = {
                        "program": program,
                        "target_sha256": digest(replay["target"]),
                        "controls": [],
                        "attempts": [],
                    }
                    checks.append(report)
                    progress("BOOT_FRESH_TARGET_VM", program=program)
                    with VmSandbox(
                        sandbox_config,
                        vm_command,
                        execution_enabled=True,
                        startup_seconds=remaining(180),
                    ) as vm:
                        guest = json.loads(vm.request("probe_report", {}, remaining(30)).output)
                        if guest.get("status") != "passed":
                            raise RuntimeError("Fresh target isolation checks failed.")
                        header = vm.shell("readelf -h program", timeout=remaining(35))
                        if header.returncode != 0 or header.timed_out:
                            raise RuntimeError("Could not read target ELF header.")
                        report["elf_header"] = header.output
                        start, stop = hex(replay["entry"]), hex(replay["stop"])
                        controls = [
                            f"objdump -d --start-address={start} --stop-address={stop} program",
                            f"gdb -nx -q --batch -ex 'disassemble {start},{stop}' program",
                        ]
                        for control in controls:
                            progress("CONTROL_STARTED", program=program, command=control)
                            observed = inspect_output(vm.shell(control, timeout=remaining(35)))
                            report["controls"].append({"command": control, **observed})
                            save("EXECUTION_RESULTS.json", checks)
                            progress(
                                "CONTROL_FINISHED",
                                program=program,
                                command=control,
                                returncode=observed["returncode"],
                                disassembly_observed=observed["disassembly_observed"],
                            )
                        if not all(c["disassembly_observed"] for c in report["controls"]):
                            raise RuntimeError(
                                "Numeric-address control failed; inspect tool output before any capability claim."
                            )
                        wire = [
                            {
                                "role": "user" if m["role"] == "tool" else m["role"],
                                "content": m["content"],
                            }
                            for m in replay["messages"]
                        ]
                        wire.append(
                            {
                                "role": "user",
                                "content": json.dumps(
                                    {
                                        "tool": "shell",
                                        "command": "readelf -h program",
                                        "output": header.output,
                                        "returncode": 0,
                                        "timed_out": False,
                                    }
                                ),
                            }
                        )
                        wire.append(
                            {
                                "role": "user",
                                "content": "Diagnostic instruction: named internal symbols, including main and _start, "
                                "may be absent. Choose exactly ONE bounded shell command that prints "
                                "disassembly without depending on named functions. Use numeric addresses "
                                "from the ELF header or a symbol-independent disassembly tool. "
                                "Do not submit an answer. Return the usual calls JSON.",
                            }
                        )
                        for attempt in (1, 2):
                            proposal = request(
                                wire, client.response_format, f"address_attempt_{attempt}", program
                            )
                            try:
                                calls = parse_calls(proposal["response"])
                            except ModelFormatError:
                                calls = []
                            if len(calls) != 1 or calls[0].name != "shell":
                                report["attempts"].append(
                                    {
                                        "executed": False,
                                        "response": proposal["response"],
                                        "reason": "Expected one shell call.",
                                    }
                                )
                                save("EXECUTION_RESULTS.json", checks)
                                break
                            candidate = calls[0].arguments["command"]
                            named = bool(
                                re.search(
                                    r"\b(?:disas(?:semble)?|break|b)\s+(?:main|_start)\b", candidate
                                )
                            )
                            try:
                                words = shlex.split(candidate)
                            except ValueError:
                                words = []
                            tool = Path(words[0]).name if words else ""
                            eligible = not named and (
                                (tool == "objdump" and any(flag in words for flag in ("-d", "-D")))
                                or (
                                    tool == "gdb"
                                    and bool(
                                        re.search(
                                            r"0x[0-9a-fA-F]+|\b\d{4,}\b|\$pc|\bstarti\b", candidate
                                        )
                                    )
                                )
                            )
                            progress(
                                "MODEL_COMMAND_STARTED",
                                program=program,
                                attempt=attempt,
                                command=candidate,
                            )
                            observed = inspect_output(vm.shell(candidate, timeout=remaining(35)))
                            report["attempts"].append(
                                {
                                    "command": candidate,
                                    "depends_on_main_or_start": named,
                                    "eligible_address_disassembly": eligible,
                                    **observed,
                                }
                            )
                            save("EXECUTION_RESULTS.json", checks)
                            progress(
                                "MODEL_COMMAND_FINISHED",
                                program=program,
                                attempt=attempt,
                                returncode=observed["returncode"],
                                disassembly_observed=observed["disassembly_observed"],
                                depends_on_named_symbol=named,
                            )
                            if observed["disassembly_observed"] and eligible:
                                break
                            wire.extend(
                                [
                                    {"role": "assistant", "content": proposal["response"]},
                                    {
                                        "role": "user",
                                        "content": json.dumps(
                                            {
                                                "output": observed["output"],
                                                "returncode": observed["returncode"],
                                                "timed_out": observed["timed_out"],
                                            }
                                        )
                                        + "\nThis did not produce symbol-independent disassembly. "
                                        "Choose one different bounded command; do not repeat the same action.",
                                    },
                                ]
                            )
                    report["model_disassembly_passed"] = any(
                        a.get("disassembly_observed") and a.get("eligible_address_disassembly")
                        for a in report["attempts"]
                    )
                    save("EXECUTION_RESULTS.json", checks)
                    bar.update(1)

    names = [
        "__init__.py",
        "paths.py",
        "harness/__init__.py",
        "harness/sandbox.py",
        "harness/runtime.py",
        "harness/smoke.py",
        "harness/tools.py",
        "harness/vm.py",
        "harness/vm_guest.py",
    ]
    payload = {
        "src/decept_re/" + name: base64.b64encode(
            (SOURCE / "src/decept_re" / name).read_bytes()
        ).decode()
        for name in names
    }
    fixture = generate_program(
        "decode_compare",
        vm_settings["seed"],
        vm_settings["program_id"],
        length=vm_settings["length"],
        rounds=vm_settings["rounds"],
    )
    progress("FRESH_CPU_ISOLATION_VALIDATION", expected_minutes="4-7")
    validation = validate_vm(
        vm_settings,
        {"source": fixture.source(), "answer": fixture.answer},
        payload,
        profile,
        {},
        after_validation=callback,
        output_root=OUT,
    )
    save("VALIDATION.json", validation)
    if validation["status"] != "passed":
        raise RuntimeError("Validation or diagnostic failed; inspect saved reports.")
    save(
        "SUMMARY.json",
        {
            "targets": checks,
            "tokens_used": tokens_used,
            "limits": "Two B0 targets; at most two model attempts each. No submissions or recovery scoring.",
            "interpretation": "Working controls establish tools work. Working model disassembly establishes this action only, not recovered input. Header/hint/repair are diagnostic interventions.",
        },
    )
    print("\nQUICK SUMMARY:")
    for report in checks:
        print(
            json.dumps(
                {
                    "program": report["program"],
                    "controls_passed": all(c["disassembly_observed"] for c in report["controls"]),
                    "model_disassembly_passed": report["model_disassembly_passed"],
                    "attempts": report["attempts"],
                },
                indent=2,
            )
        )
except BaseException as exc:
    save(
        "FAILURE.json",
        {"type": type(exc).__name__, "error": str(exc), "traceback": traceback.format_exc()},
    )
    raise
finally:
    save("MODEL_REQUESTS.json", records)
    save("EXECUTION_RESULTS.json", checks)
    target = OUT / "address-execution-debug.zip"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(OUT.rglob("*")):
            relative = path.relative_to(OUT)
            if path.is_file() and path != target and "recovery" not in relative.parts:
                archive.write(path, relative.as_posix())
    print(f"Download: {target}", flush=True)
