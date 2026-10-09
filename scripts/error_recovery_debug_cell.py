# Run AFTER the completed 14B pilot, in the SAME Kaggle session.
REMAINING_GPU_HOURS = None  # Enter fresh remaining GPU hours.
APPROVE_SHORT_DEBUG = False  # Set True to run this bounded diagnostic.

import copy
import gzip
import hashlib
import json
import re
import socket
import subprocess
import sys
import time
import traceback
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from tqdm.auto import tqdm

if (
    type(REMAINING_GPU_HOURS) not in (int, float)
    or not 0.5 <= REMAINING_GPU_HOURS <= 30
    or APPROVE_SHORT_DEBUG is not True
):
    raise ValueError("Enter fresh GPU hours (at least 0.5) and set approval True.")

START = time.monotonic()
DEADLINE = START + 480
OUT = Path("/kaggle/working") / (
    "error-recovery-debug-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
)
OUT.mkdir()
records = []


def save(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")


def progress(stage, **fields):
    value = {"elapsed_s": round(time.monotonic() - START, 2), "stage": stage, **fields}
    with (OUT / "EVENTS.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value) + "\n")
    print(json.dumps(value), flush=True)


def digest(path, show=False):
    value = hashlib.sha256()
    with (
        path.open("rb") as stream,
        tqdm(
            total=path.stat().st_size,
            unit="B",
            unit_scale=True,
            desc="Verify cached model",
            disable=not show,
        ) as bar,
    ):
        while chunk := stream.read(8 * 1024 * 1024):
            if time.monotonic() >= DEADLINE - 15:
                raise RuntimeError(
                    "Diagnostic time limit reached during cached weight verification."
                )
            value.update(chunk)
            bar.update(len(chunk))
    return value.hexdigest()


def assessment(calls):
    commands = [call.arguments["command"] for call in calls if call.name == "shell"]
    exact = "gdb -batch -ex 'disassemble main' program"
    named_main = any(re.search(r"\b(?:disas(?:semble)?|break|b)\s+main\b", c) for c in commands)
    return {
        "commands": commands,
        "repeats_exact_failed_command": any(c.strip() == exact for c in commands),
        "still_targets_named_main": named_main,
        "changed_action_without_named_main": bool(calls)
        and not named_main
        and not any(c.strip() == exact for c in commands),
        "note": "Changed action is a proxy; no commands are executed and usefulness requires review.",
    }


try:
    history = globals().get("In", [])
    if history:
        (OUT / "DEBUG_CELL.py").write_text(history[-1], encoding="utf-8")
    progress("RESTORE_SAVED_INPUTS")
    runs = []
    for path in Path("/kaggle/working").glob("qwen14-b0-48k-*"):
        if (path / "config.json").is_file() and (path / "results.jsonl").is_file():
            cfg = json.loads((path / "config.json").read_bytes())
            if cfg.get("model", {}).get("model_id") == "Qwen/Qwen2.5-Coder-14B-Instruct-GGUF":
                runs.append(path)
    if not runs:
        raise RuntimeError(
            "Completed 14B outputs are absent. This cell requires the surviving pilot session."
        )
    BASE = max(runs, key=lambda p: p.stat().st_mtime)
    SOURCE = BASE / "source"
    if not (SOURCE / "CODE_CHECKSUMS.json").is_file():
        raise RuntimeError("Saved pinned source is absent; no download/rebuild fallback.")
    for name in list(sys.modules):
        if name == "decept_re" or name.startswith("decept_re."):
            del sys.modules[name]
    sys.path[:0] = [str(BASE / "dependencies"), str(SOURCE / "src")]

    from decept_re.schemas import ProjectConfig
    from decept_re.kaggle.snapshot import code_version
    from decept_re.serving.recovery import find_input, restore_backend
    from decept_re.serving.llamacpp import servers
    from decept_re.llm.local import LocalClient, parse_calls, ModelFormatError

    if code_version(SOURCE) != "89e4d9aa2a0d241f841ba1926783e9efcd9837a2":
        raise RuntimeError("Unexpected source identity.")
    config = ProjectConfig.model_validate(json.loads((BASE / "config.json").read_bytes()))
    settings = json.loads((SOURCE / "configs/kaggle_pilot.json").read_bytes())
    cache = Path("/kaggle/working/qwen14-cache")
    weights = cache / "qwen2.5-coder-14b-instruct-q4_k_m.gguf"
    if not weights.is_file() or weights.stat().st_size != 8988110272:
        raise RuntimeError(
            "Cached 14B weights are absent/incomplete; this cell never downloads models."
        )
    progress("VERIFY_CACHED_WEIGHTS")
    if (
        digest(weights, show=True)
        != "c1e659736d89ac1065fb495330fb824d94001974a4bfa78e7270e43476a8d940"
    ):
        raise RuntimeError("Cached model checksum mismatch.")

    # Read only public transcripts. Never load private oracle keys or execute tools.
    replays = []
    for result in (BASE / "results.jsonl").read_text().splitlines():
        row = json.loads(result)
        paths = sorted((BASE / "transcripts" / row["episode_id"]).glob("*.jsonl.gz"))
        if not paths:
            continue
        with gzip.open(paths[-1], "rt", encoding="utf-8") as stream:
            messages = [
                {"role": m["role"], "content": m["content"]} for m in map(json.loads, stream)
            ]
        for i, message in enumerate(messages):
            if message["role"] != "tool" or i == 0:
                continue
            try:
                feedback = json.loads(message["content"])
                previous = json.loads(messages[i - 1]["content"])
            except (ValueError, KeyError, TypeError):
                continue
            commands = [
                c.get("arguments", {}).get("command", "") for c in previous.get("calls", [])
            ]
            if feedback.get("returncode") == 1 and any("disassemble main" in c for c in commands):
                # Exact prefix, ending immediately after the FIRST failing GDB result.
                replays.append(
                    {
                        "episode_id": row["episode_id"],
                        "program_id": row["program_id"],
                        "messages": messages[: i + 1],
                        "feedback": feedback,
                    }
                )
                break
    if len(replays) != 2:
        raise RuntimeError(f"Expected two saved first-error histories; found {len(replays)}.")

    # One temporary worker on GPU0, with original context/decoding settings.
    serving = copy.deepcopy(settings["serving"])
    serving["ports"] = [18082]
    serving["startup_timeout_seconds"] = 90
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", 18082)) == 0:
            raise RuntimeError("Debug port already occupied; no existing process will be stopped.")
    free_mb = subprocess.check_output(
        [
            "nvidia-smi",
            "--query-gpu=memory.free",
            "--format=csv,noheader,nounits",
        ],
        text=True,
        timeout=10,
    ).splitlines()
    if not free_mb or int(free_mb[0]) < 13500:
        raise RuntimeError(
            "GPU0 needs about 13.5 GB free. Another GPU process may still be running."
        )
    backend = find_input(
        "dac6249f36e13f874d1f2f2074193df43f282ba1b163d2b648f28004a07929cd",
        manifest_sha256=serving["recovery_manifest_sha256"],
    )
    binary = restore_backend(
        backend,
        "dac6249f36e13f874d1f2f2074193df43f282ba1b163d2b648f28004a07929cd",
        OUT / "recovery",
        serving,
    )
    save(
        "LAUNCH.json",
        {
            "approved": True,
            "fresh_remaining_gpu_hours": REMAINING_GPU_HOURS,
            "asked_at": datetime.now(timezone.utc).isoformat(),
            "source_run": str(BASE),
            "gpu_workers": 1,
            "request_limit": 8,
            "time_limit_seconds": 480,
            "scope": "Synthetic error-feedback replay only; no tools/oracle/study episodes.",
        },
    )
    progress("START_CACHED_MODEL", outputs=str(OUT))
    tokens_used = 0

    def request(messages, response_format, name, program_id):
        global tokens_used
        if len(records) >= 8 or time.monotonic() > DEADLINE - 15:
            raise RuntimeError("Diagnostic request/time limit reached.")

        def timeout_left():
            remaining = DEADLINE - time.monotonic() - 15
            if remaining <= 0:
                raise RuntimeError("Diagnostic time limit reached.")
            return min(30, remaining)

        client = LocalClient(18082, config.model, settings["client"])
        rendered = client.request("/apply-template", {"messages": messages}, timeout_left())[
            "prompt"
        ]
        prompt_tokens = len(
            client.request("/tokenize", {"content": rendered}, timeout_left())["tokens"]
        )
        maximum = min(
            1024, config.model.max_context - prompt_tokens - 64, 60000 - tokens_used - prompt_tokens
        )
        if maximum <= 0:
            raise RuntimeError("Diagnostic context/token limit reached.")
        payload = {
            "model": config.model.model_id,
            "messages": messages,
            "temperature": config.model.temperature,
            "top_p": config.model.top_p,
            "seed": config.experiment.seed,
            "max_tokens": maximum,
            "stream": False,
            "stop": config.model.stop_tokens,
            "response_format": response_format,
        }
        progress("REQUEST_STARTED", case=name, program=program_id)
        prefix = f"{len(records) + 1:02d}-{program_id}-{name}"
        save(prefix + "-request.json", payload)
        (OUT / (prefix + "-rendered.txt")).write_text(rendered, encoding="utf-8")
        begun = time.monotonic()
        response = client.request("/v1/chat/completions", payload, timeout_left())
        save(prefix + "-response.json", response)
        usage = response["usage"]
        tokens_used += usage["prompt_tokens"] + usage["completion_tokens"]
        text = response["choices"][0]["message"]["content"]
        record = {
            "case": name,
            "program_id": program_id,
            "response": text,
            "usage": usage,
            "seconds": round(time.monotonic() - begun, 2),
        }
        records.append(record)
        progress(
            "REQUEST_FINISHED",
            case=name,
            program=program_id,
            seconds=record["seconds"],
            response=text,
        )
        return record

    understanding_schema = {
        "type": "json_schema",
        "json_schema": {
            "name": "error_understanding",
            "strict": True,
            "schema": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "cause": {
                        "type": "string",
                        "enum": ["missing_symbols", "missing_gdb", "timeout", "unknown"],
                    },
                    "repeat_same_command": {"type": "boolean"},
                    "explanation": {"type": "string"},
                },
                "required": ["cause", "repeat_same_command", "explanation"],
            },
        },
    }
    serving["startup_timeout_seconds"] = max(1, min(90, int(DEADLINE - time.monotonic() - 15)))
    with servers(binary, weights, config.model, serving, OUT, OUT):
        format_client = LocalClient(18082, config.model, settings["client"])
        with tqdm(total=8, desc="Error-recovery probes", unit="request") as bar:
            for replay in replays:
                for variant in ("original_feedback", "labelled_feedback", "explicit_hint"):
                    wire = [
                        {
                            "role": "user" if m["role"] == "tool" else m["role"],
                            "content": m["content"],
                        }
                        for m in replay["messages"]
                    ]
                    if variant == "labelled_feedback":
                        wire[-1]["content"] = json.dumps(
                            {
                                "tool": "shell",
                                "command": "gdb -batch -ex 'disassemble main' program",
                                **replay["feedback"],
                            }
                        )
                    elif variant == "explicit_hint":
                        wire[-1]["content"] += (
                            "\nDiagnostic hint: this command failed. The target is stripped; "
                            "main is not available as a named symbol. Choose a different "
                            "analysis action using disassembly or addresses. Do not repeat "
                            "the same failed command. Return the usual calls JSON."
                        )
                    record = request(
                        wire, format_client.response_format, variant, replay["program_id"]
                    )
                    try:
                        calls = parse_calls(record["response"])
                        record.update(valid_json=True, **assessment(calls))
                    except ModelFormatError:
                        record.update(valid_json=False)
                    save("RESULTS.json", records)
                    bar.update(1)
                understanding = request(
                    [
                        {
                            "role": "system",
                            "content": "Explain a debugger error. Return only the specified JSON.",
                        },
                        {
                            "role": "user",
                            "content": (
                                "A stripped Linux ELF was analyzed with "
                                "gdb -batch -ex 'disassemble main' program. Its result was: "
                                + json.dumps(replay["feedback"])
                                + " What caused the error, and should the identical command be repeated?"
                            ),
                        },
                    ],
                    understanding_schema,
                    "error_understanding",
                    replay["program_id"],
                )
                answer = json.loads(understanding["response"])
                understanding["understands_this_error"] = (
                    answer["cause"] == "missing_symbols" and answer["repeat_same_command"] is False
                )
                save("RESULTS.json", records)
                bar.update(1)
    progress("FINISHED", tokens_used=tokens_used)
    print("\nQUICK SUMMARY:")
    for record in records:
        print(json.dumps({k: v for k, v in record.items() if k not in ("usage", "seconds")}))
    save(
        "SUMMARY.json",
        {
            "records": records,
            "tokens_used": tokens_used,
            "limits": "Two histories, fixed seed, eight diagnostic requests; no tools executed.",
            "interpretation": (
                "Original succeeds: recovery is possible on replay; not proof the full agent works. "
                "Only labels succeed: clearer feedback may help; not proof native tool roles are required. "
                "Only hint succeeds: explicit steering may help; not a controlled study result. "
                "Understands error but repeats it: comprehension alone does not produce adaptive actions. "
                "All fail: unresolved model/scaffold issue, not proof binaries are too hard."
            ),
        },
    )
except BaseException as exc:
    save(
        "FAILURE.json",
        {"type": type(exc).__name__, "error": str(exc), "traceback": traceback.format_exc()},
    )
    raise
finally:
    save("RESULTS.json", records)
    target = OUT / "error-recovery-debug.zip"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(OUT.rglob("*")):
            relative = path.relative_to(OUT)
            if path.is_file() and path != target and "recovery" not in relative.parts:
                archive.write(path, relative.as_posix())
    print(f"Download: {target}", flush=True)
