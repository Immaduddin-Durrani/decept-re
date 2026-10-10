"""Gated D-058/059/060 local reruns; historical evidence remains immutable."""

from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import time
from types import SimpleNamespace

from ..env import load_secret
from ..orchestration.storage import atomic_json
from ..paths import project_root
from ..schemas import Message, OracleClass
from .local_linux import digest
from .local_reliability import run as run_comparison
from .paper_prepare import vm
from .paper_protocol import SYSTEM_V2, SCHEMA_V2, SUBMISSION_EXAMPLE, PaperTools, parse_paper


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def gates(root, settings, out, event):
    """Probe real hosted outputs and dispatch only exact allowlisted dummy commands."""
    key = load_secret("NVIDIA_KEY", "local")
    out.mkdir(parents=True, exist_ok=True)
    adapter = module(root / "scripts/nim_b0_client.py", "followup_adapter")
    counter_class = module(root / "scripts/nim_token_counter.py", "followup_counter").TokenCounter
    counter_super = counter_class((root / "notebooks/nim-tokenizer.zip").read_bytes())
    counter_ultra = counter_class((root / settings["tokenizers"]["ultra"]).read_bytes())
    registry = json.loads((root / "configs/nim_matrix_models.json").read_bytes())
    records = []
    selected = {}

    def save(path, value):
        clean = json.loads(json.dumps(value).replace(key, "[REDACTED]"))
        atomic_json(out / path, clean)

    old = root / "data/nim-local-linux/paper-rich-v5"
    manifest = json.loads((old / "RICH_TOOLS_VALIDATION.json").read_bytes())
    if not manifest or not all(r["passed"] for r in manifest.values()):
        raise RuntimeError("Previous actual tool validation incomplete")
    proof = json.loads((root / settings["assets"] / "VM_READY.json").read_bytes())
    for name, sha in proof["files"].items():
        if digest(root / settings["assets"] / name) != sha:
            raise RuntimeError("Prepared runtime checksum mismatch")
    image = old / "easy-fresh-001/easy.cpio.gz"
    commands = ["printf '%s\\n' 'quote\"check'", SUBMISSION_EXAMPLE.replace("CANDIDATE", "probe")]
    event("PREPARATION_STAGE", stage="offline_dummy_dispatch_and_live_format_probes")
    with vm(settings, image, out / "dummy-console.log") as guest:
        s4 = json.loads(guest.request("probe_report", {}, 30).output)
        save("S4_DUMMY.json", s4)
        if s4["status"] != "passed":
            raise RuntimeError("Dummy Linux isolation check failed")
        dummy_oracle = SimpleNamespace(
            score=lambda answer, timeout: (
                (OracleClass.CORRECT if answer == "probe" else OracleClass.WRONG),
                None,
            )
        )
        for profile in settings["profiles"]:
            label = profile["id"]
            counter = counter_ultra if profile["model"] == "ultra" else counter_super
            modes = (
                ["response_format", "prompt", "guided_json"]
                if profile["model"] == "ultra"
                else ["response_format", "prompt"]
            )
            for mode in modes:
                scope = label + "-" + mode
                event("PREPARATION_STAGE", stage="format_probe", profile=label, transport=mode)
                client = adapter.NimClient(
                    key,
                    SimpleNamespace(
                        model_id=registry[profile["model"]]["model_id"],
                        max_context=16384,
                        temperature=1.0,
                        top_p=0.95,
                    ),
                    lambda name, value: save(scope + "/" + name, value),
                    lambda *a, **k: None,
                    time.monotonic() + 600,
                    counter=lambda wire: counter.count(wire, effort=profile["effort"]),
                    schema=None if mode == "prompt" else SCHEMA_V2,
                    schema_transport="response_format" if mode == "prompt" else mode,
                    effort=profile["effort"],
                    reasoning_budget=profile.get("reasoning_budget", 2048),
                    max_generation=4096,
                    request_limit=4,
                    token_limit=100000,
                    request_timeout=180,
                    reserve_output=True,
                    response_parser=parse_paper,
                    require_reasoning_usage=profile.get("require_reasoning_usage", True),
                )
                harness = SimpleNamespace(
                    execution_enabled=True,
                    tool_output_head_bytes=guest.config.output_head_bytes,
                    tool_output_tail_bytes=guest.config.output_tail_bytes,
                    max_wall_seconds=600,
                    max_submissions=3,
                    tools=["shell", "file_reader", "submit"],
                )
                tools = PaperTools(guest, dummy_oracle, harness)
                history = [Message(role="system", content=SYSTEM_V2)]
                record = {"profile": label, "transport": mode, "passed": False, "dispatch": []}
                try:
                    for command in commands:
                        history.append(
                            Message(
                                role="user",
                                content="Dummy protocol test, not a binary-solving episode. "
                                "Copy this exact command into a valid command/reason object: "
                                + command,
                            )
                        )
                        response = client.complete(
                            history,
                            seed=90552,
                            timeout=500,
                            remaining_tokens=100000 - client.total_tokens,
                        )
                        if (
                            response.malformed
                            or len(response.calls) != 1
                            or response.calls[0].arguments["command"] != command
                        ):
                            raise ValueError(
                                "Exact quoting/command probe failed; no guessed repair"
                            )
                        result = tools.invoke(response.calls[0])
                        output = (
                            result.output if hasattr(result, "output") else result.model_dump_json()
                        )
                        history += [
                            Message(role="assistant", content=response.text),
                            Message(role="tool", content=output, tool_call_id="0"),
                        ]
                        record["dispatch"].append(
                            {"returncode": getattr(result, "returncode", 0), "output": output}
                        )
                        if getattr(result, "returncode", 0) or getattr(result, "timed_out", False):
                            raise RuntimeError("Real dummy command dispatch failed")
                    if not tools.submissions or tools.submissions[-1].oracle_class != "correct":
                        raise RuntimeError("Dummy private scoring did not confirm submission")
                    record["passed"] = True
                except Exception as error:
                    record["error_type"] = type(error).__name__
                    record["provider_error"] = client.last_failure
                record["requests"] = client.sequence
                record["reported_tokens"] = client.total_tokens
                record["unknown_usage_reserved"] = 16384 if client.last_failure is not None else 0
                records.append(record)
                save("PROBE_RESULTS.json", records)
                event(
                    "PREPARATION_STAGE",
                    stage="format_probe_result",
                    profile=label,
                    transport=mode,
                    passed=record["passed"],
                    error_type=record.get("error_type"),
                )
                if record["passed"] and label not in selected:
                    selected[label] = mode
        if len(selected) != len(settings["profiles"]):
            raise RuntimeError(
                "A model profile did not pass quote/multi-turn/private-submission gates"
            )
    save("SELECTED_TRANSPORTS.json", selected)
    return selected


def run(path):
    root = project_root()
    settings = json.loads(Path(path).read_bytes())
    out = (root / settings["output"]).resolve()
    if not out.is_relative_to((root / "data").resolve()):
        raise ValueError("Output must be inside project data")
    out.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    prior = (
        json.loads((out / "SUMMARY.json").read_bytes()).get("elapsed_s", 0)
        if (out / "SUMMARY.json").exists()
        else 0
    )
    deadline = start + max(0, settings["batch_seconds"] - prior)
    identity = {
        "settings": digest(Path(path)),
        "jobs": {job["config"]: digest(root / job["config"]) for job in settings["jobs"]},
        "sources": {
            name: digest(root / name)
            for name in (
                "scripts/nim_b0_client.py",
                "src/decept_re/kaggle/followup.py",
                "src/decept_re/kaggle/provider_retry.py",
                "src/decept_re/kaggle/paper_protocol.py",
                "src/decept_re/kaggle/local_linux.py",
                "src/decept_re/kaggle/local_reliability.py",
            )
        },
    }
    if (out / "IDENTITY.json").exists() and json.loads(
        (out / "IDENTITY.json").read_bytes()
    ) != identity:
        raise ValueError("Followup source/config identity changed; use a new output")
    atomic_json(out / "IDENTITY.json", identity)
    key = load_secret("NVIDIA_KEY", "local")

    def event(action, **values):
        line = json.dumps(
            {
                "elapsed_s": round(time.monotonic() - start, 2),
                "action": action,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                **values,
            }
        ).replace(key, "[REDACTED]")
        with (out / "PROGRESS.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
        print(line, flush=True)

    children = []

    def summary(status, **extra):
        rows = []
        for child in children:
            p = out / child / "SUMMARY.json"
            if p.exists():
                rows.extend(json.loads(p.read_bytes()).get("records", []))
        atomic_json(
            out / "SUMMARY.json",
            {
                "status": status,
                "children": children,
                "records": rows,
                "elapsed_s": round(prior + time.monotonic() - start, 2),
                **extra,
            },
        )

    summary("running", stage="compatibility_gates")
    try:
        selected = gates(root, settings, out / "compatibility", event)
        gate_records = json.loads((out / "compatibility/PROBE_RESULTS.json").read_bytes())
        shared_path = out / "SHARED_API_LEDGER.json"
        shared = (
            json.loads(shared_path.read_bytes())
            if shared_path.exists()
            else {"requests": 0, "tokens": 0, "unknown_usage_reserved": 0}
        )
        shared["requests"] += sum(r["requests"] for r in gate_records)
        shared["tokens"] += sum(r["reported_tokens"] for r in gate_records)
        shared["unknown_usage_reserved"] += sum(r["unknown_usage_reserved"] for r in gate_records)
        atomic_json(shared_path, shared)
        for job in settings["jobs"]:
            name = job["name"]
            children.append(name)
            child = json.loads((root / job["config"]).read_bytes())
            if child.get("paper_prompt_version") == "v2":
                for profile in child["profiles"]:
                    mode = selected[profile["id"]]
                    profile["schema"] = "prompt" if mode == "prompt" else "schema"
                    profile["schema_transport"] = "response_format" if mode == "prompt" else mode
            child["output"] = str((out / name).relative_to(root)).replace("\\", "/")
            child.update(
                shared_api_ledger=str(shared_path.relative_to(root)).replace("\\", "/"),
                shared_max_requests=settings["max_requests"],
                shared_max_api_tokens=settings["max_api_tokens"],
            )
            saved = out / (name + "-settings.json")
            atomic_json(saved, child)
            event("PREPARATION_STAGE", stage="start_comparison", comparison=name)
            summary("running", stage=name)
            code = run_comparison(saved, batch_deadline=deadline)
            result = json.loads((out / name / "SUMMARY.json").read_bytes())
            if code or result["status"] != "completed":
                summary(
                    "pending",
                    stage=name,
                    reason="Comparison stopped; inspect child reports and resume same config",
                )
                return 1
        summary("completed")
        event("BATCH_FINISHED")
        return 0
    except Exception as error:
        summary(
            "setup_or_run_failed",
            error_type=type(error).__name__,
            error=str(error).replace(key, "[REDACTED]")[:250],
        )
        event(
            "PREPARATION_FAILED",
            error_type=type(error).__name__,
            detail=str(error).replace(key, "[REDACTED]")[:250],
        )
        return 1


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    raise SystemExit(run(parser.parse_args().config))
