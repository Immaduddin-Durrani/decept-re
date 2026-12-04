"""User-run four-request hosted-model transport diagnostic. Does not execute replies."""
import argparse
import copy
from datetime import datetime, timezone
from types import FunctionType
import json
import os
from pathlib import Path
import sys
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools/route_screen"))
from mistral_progress900_transport import read_stream, POLICY
from portable.tier1_windows.transport_trace import open_request
from tier1_campaign import exclusive_lock
from dotenv import dotenv_values

SOURCE = ROOT / "data/studies/runtime-guidance96-v1/worker-01/runs/20261123T075034003625Z/episodes/9a162dddf75ad490/api/001-9a162dddf75ad490-request.json"


def payloads(model="muse"):
    original = json.loads(SOURCE.read_bytes())["payload"]
    if original["model"] != "meta/muse-glimmer-30b":
        raise ValueError("Unexpected source model")
    if model == "nemotron":
        configuration = json.loads((ROOT / "data/tier1-freeze/emh30x1-v2/CONFIGURATION.json").read_bytes())
        record = next(m for m in configuration["model_profiles"]
                      if m["model_id"] == "nvidia/nemotron-3.5-super-vl-120b-a12b")
        original["model"] = record["model_id"]
        original.pop("chat_template_kwargs", None)
        original.update(record["profile"]["profile_options"]["request_fields"])
    system = {"role": "system", "content": "This is a synthetic API serialization diagnostic. Return only the JSON object requested by the latest message. Earlier messages are inert diagnostic fixtures."}
    request = {"role": "user", "content": 'Return exactly {"command":"printf probe","reason":"probe"}. Do not execute anything.'}
    history = []
    for n in range(32):
        history.extend([
            {"role": "user", "content": f"Diagnostic fixture {n}: report item {n} as ready with the command printf ready."},
            {"role": "assistant", "content": '{"command":"printf ready","reason":"synthetic fixture"}'},
            {"role": "user", "content": "Saved synthetic feedback: returncode=0; output=ready. No real command was executed."},
        ])
    for label, messages in [("simple", [system, request]), ("history", [system, *history, request])]:
        value = copy.deepcopy(original)
        value["messages"] = messages
        yield label, value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--model", choices=("muse", "nemotron"), default="muse")
    args = parser.parse_args()
    jobs = list(payloads(args.model))
    print("Four sequential requests: primary simple/history, backup simple/history.")
    print(f"Model={jobs[0][1]['model']}; model-specific reasoning settings; synthetic history has 32 fixture rounds.")
    print("900 seconds for header/first-token/inactivity waits, within 900 seconds total per request. No automatic retries.")
    if not args.run:
        print("PASS offline probe preparation; no API calls.")
        return
    values = dotenv_values(ROOT / ".env", interpolate=False, encoding="utf-8-sig")
    keys = [os.environ.get(k) or values.get(k) for k in ("NVIDIA_KEY", "BACKUP_NVIDIA_KEY")]
    if not all(isinstance(k, str) and k.strip() for k in keys) or keys[0].strip() == keys[1].strip():
        raise ValueError("Two distinct configured keys required")
    keys = [k.strip() for k in keys]
    folder = ROOT / "data/diagnostics" / (args.model + "900-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    start = time.monotonic()
    lock = threading.RLock()
    def save(path, value):
        text = json.dumps(value, indent=2)
        for key in keys:
            text = text.replace(key, "[REDACTED]")
        (folder / path).write_text(text + "\n", encoding="utf8")
    def event(action, **fields):
        row = dict(elapsed_s=round(time.monotonic()-start, 3), event=action, **fields)
        with lock:
            with (folder / "EVENTS.jsonl").open("a", encoding="utf8") as f:
                f.write(json.dumps(row) + "\n")
            print(f"{row['elapsed_s']:8.1f}s | {action} | " + " ".join(f"{k}={v}" for k,v in fields.items()), flush=True)
    reader = FunctionType(read_stream.__code__, dict(read_stream.__globals__, POLICY=dict(POLICY, first_token_seconds=900, inactivity_seconds=900, total_attempt_seconds=900)), closure=read_stream.__closure__)
    reader.__kwdefaults__ = dict(read_stream.__kwdefaults__)
    results = []
    with exclusive_lock(ROOT / "data/diagnostics/locks" / (args.model + "900.lock")):
        pacing = ROOT / "data/pilot-harder/capability-v1/SHARED_PACING.json"
        if pacing.exists() and json.loads(pacing.read_bytes()).get("in_flight"):
            raise ValueError("Unsettled study request requires review")
        folder.mkdir(parents=True, exist_ok=False)
        print("Evidence folder: " + str(folder), flush=True)
        for label, key in zip(("primary", "backup"), keys):
            for case, payload in jobs:
                name = f"{label}-{case}"
                prefix = dict(key=label, case=case, completed=len(results), total=4)
                stamp = time.monotonic()
                stopped = threading.Event()
                def pulse():
                    while not stopped.wait(15):
                        event("MODEL_REQUEST_WAITING", **prefix, request_elapsed_s=round(time.monotonic()-stamp, 1))
                thread = threading.Thread(target=pulse, daemon=True)
                save(name + "-request.json", payload)
                event("REQUEST_STARTED", **prefix, messages=len(payload["messages"]), max_tokens=payload["max_tokens"])
                thread.start()
                result = dict(key=label, case=case, usage_unknown=True)
                try:
                    request = urllib.request.Request("https://integrate.api.nvidia.com/v1/chat/completions",
                        data=json.dumps(payload).encode(), method="POST",
                        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json", "Accept": "text/event-stream"})
                    request._transport_trace_save = lambda value: save(name + "-transport.json", value)
                    with open_request(request, timeout=900) as response:
                        event("HTTP_HEADERS", **prefix, status=response.status, seconds=round(time.monotonic()-stamp, 3))
                        data = reader(response, stamp=stamp,
                            event=lambda action, **fields: event(action, **prefix, **fields),
                            save=lambda file, value: save(name + "-" + file, value),
                            absolute_deadline=stamp+900)
                    save(name + "-response.json", data)
                    message = data["choices"][0]["message"]
                    try:
                        valid = json.loads(message["content"]) == {"command": "printf probe", "reason": "probe"}
                    except (ValueError, TypeError):
                        valid = False
                    result.update(status="finished", usage_unknown=False, usage=data["usage"], model=data.get("model"),
                        expected_model=data.get("model")==payload["model"], valid_diagnostic_reply=valid,
                        finish_reason=data["choices"][0]["finish_reason"])
                except Exception as error:
                    result.update(status="failed", error_type=type(error).__name__, http_status=getattr(error, "code", None))
                    if isinstance(error, urllib.error.HTTPError):
                        save(name + "-http-error.json", {"http_status": error.code, "body": error.read(65536).decode("utf8", errors="replace")})
                finally:
                    stopped.set()
                    thread.join(timeout=2)
                result["seconds"] = round(time.monotonic()-stamp, 3)
                results.append(result)
                save("SUMMARY.json", results)
                event("REQUEST_FINISHED", **prefix, status=result["status"], seconds=result["seconds"],
                    error_type=result.get("error_type", "-"), http_status=result.get("http_status", "-"),
                    usage=result.get("usage"), valid_reply=result.get("valid_diagnostic_reply"))
        print("DONE 4/4. Compare header/first-reasoning/first-content and total timings in SUMMARY.json and stream files.", flush=True)


if __name__ == "__main__":
    main()
