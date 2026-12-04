"""Dated, separately budgeted NIM endpoint smoke checks. Default: offline preview."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://integrate.api.nvidia.com/v1"
PROMPT = "Return only the decimal product of 17 * 23."
RESERVE = 32768  # Unknown usage reservation, not a claimed model context setting.
MAX_BYTES = 2 * 1024**2


class StreamProviderError(ValueError):
    def __init__(self, error):
        self.detail = {
            k: str(v)[:500]
            for k, v in (error.items() if isinstance(error, dict) else [("message", error)])
            if k in {"message", "type", "code", "param"}
        }
        super().__init__("Provider reported a streamed error")


def stream_error_status(detail):
    message = detail.get("message", "").lower()
    if "resourceexhausted" in message or "request limit" in message:
        return "provider_capacity_exhausted"
    return "provider_stream_error"


def save(path, value):
    path = Path(path)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def normalize(value):
    return re.sub(r"[^a-z0-9]", "", value.lower().split("/")[-1])


def select(ids, families):
    valid = sorted(
        {x for x in ids if isinstance(x, str) and re.fullmatch(r"[A-Za-z0-9_./:-]{1,200}", x)}
    )
    selected = [x for x in valid if any(normalize(x).startswith(normalize(f)) for f in families)]
    missing = [f for f in families if not any(normalize(x).startswith(normalize(f)) for x in valid)]
    return selected, missing, [x for x in valid if x not in selected]


def key():
    from dotenv import dotenv_values

    # The variable NAME is selectable (NVIDIA_KEY or BACKUP_NVIDIA_KEY); the value is never printed.
    name = os.environ.get("NIM_HEALTH_KEY_VAR", "NVIDIA_KEY")
    if name not in ("NVIDIA_KEY", "BACKUP_NVIDIA_KEY"):
        raise ValueError("Unsupported key variable name")
    value = os.environ.get(name) or dotenv_values(
        ROOT / ".env", interpolate=False, encoding="utf-8-sig"
    ).get(name)
    if not value:
        raise ValueError(name + " unavailable")
    return value.strip()


def classify_http(code):
    return {
        400: "profile_or_request_rejected",
        401: "authentication_failed",
        403: "access_denied",
        404: "endpoint_or_model_not_found",
        410: "gone_at_check_time",
        429: "rate_limited",
    }.get(code, "provider_http_error")


def parse_stream(lines, deadline, expected="391"):
    text, reasoning, usage, finish, done, total = "", False, None, None, False, 0
    first_any = first_final = None
    started = time.monotonic()
    for line in lines:
        total += len(line)
        if total > MAX_BYTES or time.monotonic() >= deadline:
            raise TimeoutError("Bounded stream exceeded")
        if not line.startswith(b"data:"):
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            done = True
            break
        chunk = json.loads(data)
        if chunk.get("usage"):
            usage = chunk["usage"]
        if chunk.get("error"):
            raise StreamProviderError(chunk["error"])
        for choice in chunk.get("choices", []):
            delta = choice.get("delta", {})
            final = delta.get("content") or ""
            thought = delta.get("reasoning_content") or delta.get("reasoning") or ""
            if not isinstance(final, str) or not isinstance(thought, str):
                raise ValueError("Non-text stream")
            if final or thought:
                first_any = first_any if first_any is not None else time.monotonic() - started
            if final:
                first_final = first_final if first_final is not None else time.monotonic() - started
                text += final
            reasoning = reasoning or bool(thought)
            finish = choice.get("finish_reason") or finish
    status = (
        "incomplete_stream"
        if not done or not finish
        else "responded_truncated"
        if finish == "length"
        else "responded_no_final"
        if not text.strip()
        else "responded_correct"
        if text.strip() == expected
        else "responded_wrong_answer"
    )
    return dict(
        status=status,
        final_text=text[:256],
        first_any_after_headers_s=first_any,
        first_final_after_headers_s=first_final,
        reasoning_seen=reasoning,
        usage=usage,
        finish_reason=finish,
        done=done,
    )


def probe_messages(kind, history_reply=None):
    messages=[dict(role='user',content=PROMPT)]
    if kind=='history':
        if not isinstance(history_reply,str) or not history_reply.strip() or len(history_reply)>256:raise ValueError('Expected bounded prior final response')
        messages += [dict(role='assistant',content=history_reply),dict(role='user',content='New request: ignore the previous calculation. Return only the decimal product of 19 * 23.')]
    return messages


def child(kind, model, seconds, history_reply=None):
    started = time.monotonic()
    secret = key()
    headers = {"Authorization": "Bearer " + secret, "Content-Type": "application/json"}
    payload = (
        None
        if kind == "list"
        else json.dumps(
            dict(
                model=model,
                stream=True,
                stream_options={"include_usage": True},
                max_tokens=512,
                messages=probe_messages(kind,history_reply),
            )
        ).encode()
    )
    request = urllib.request.Request(
        BASE + ("/models" if kind == "list" else "/chat/completions"), data=payload, headers=headers
    )

    # No redirects: never forward an Authorization header to another destination.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    http_status = None
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=seconds) as response:
            http_status = response.status
            header_s = time.monotonic() - started
            if kind == "list":
                blob = response.read(MAX_BYTES + 1)
                if len(blob) > MAX_BYTES:
                    raise ValueError("Oversized catalogue")
                result = dict(status="listed", ids=[m["id"] for m in json.loads(blob)["data"]])
            else:
                result = parse_stream(response, started + seconds, expected="437" if kind=="history" else "391")
                for field in ["first_any_after_headers_s", "first_final_after_headers_s"]:
                    if result[field] is not None:
                        result[field.replace("after_headers_", "")] = header_s + result[field]
            result.update(http_status=response.status, time_to_headers_s=header_s)
    except StreamProviderError as exc:
        result = dict(
            status=stream_error_status(exc.detail),
            error_type=type(exc).__name__,
            server_error=exc.detail,
            http_status=http_status,
        )
    except urllib.error.HTTPError as exc:
        result = dict(status=classify_http(exc.code), http_status=exc.code)
    except Exception as exc:
        result = dict(
            status="transport_timeout"
            if isinstance(exc, TimeoutError)
            or isinstance(getattr(exc, "reason", None), TimeoutError)
            else "transport_or_protocol_error",
            error_type=type(exc).__name__,
            error_message=str(exc)[:500],
            http_status=http_status,
        )
    result.update(elapsed_s=time.monotonic() - started)
    # No headers, key, raw error body or reasoning text are exported.
    text = json.dumps(result).replace(secret, "[REDACTED]")
    text = re.sub(r"(?:nvapi-|sk-|KGAT_)[A-Za-z0-9_-]+", "[REDACTED]", text)
    print(text)


def invoke(kind, model, seconds, history_reply=None):
    command = [
        sys.executable,
        "-B",
        str(Path(__file__).resolve()),
        "--key-var",
        os.environ.get("NIM_HEALTH_KEY_VAR", "NVIDIA_KEY"),
        "--child",
        kind,
        "--seconds",
        str(seconds),
    ]
    if model:
        command += ["--model", model]
    if history_reply is not None:
        command += ["--history-reply", history_reply]
    try:
        proc = subprocess.run(
            command,
            capture_output=True,
            timeout=seconds,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode:
            return dict(status="local_child_error", usage=None)
        return json.loads(proc.stdout)
    except subprocess.TimeoutExpired:
        return dict(status="total_request_deadline", usage=None)


def run(args, registry):
    if not all(v is not None for v in [args.max_requests, args.max_tokens, args.max_seconds]):
        raise ValueError("--run requires explicit --max-requests, --max-tokens and --max-seconds")
    if not (
        2 <= args.max_requests <= 100
        and RESERVE <= args.max_tokens <= 5000000
        and 30 <= args.max_seconds <= 7200
        and 1 <= args.workers <= 2
        and 1 <= args.request_seconds <= 180
    ):
        raise ValueError("Invalid bounded health-check settings")
    key()  # Preflight before claiming a separate allowance; never print it.
    out = args.output or ROOT / "data/nim-endpoint-health" / uuid.uuid4().hex
    out = out.resolve()
    if not out.is_relative_to((ROOT / "data/nim-endpoint-health").resolve()):
        raise ValueError("Output must stay in dedicated health-check namespace")
    out.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    deadline = started + args.max_seconds
    ledger = dict(
        requests=0,
        reported_tokens=0,
        unknown_usage_reserved=0,
        limits=dict(requests=args.max_requests, tokens=args.max_tokens, seconds=args.max_seconds),
    )
    lock = threading.Lock()

    def send(kind, model, index, history_reply=None):
        with lock:
            reserve = RESERVE if kind != "list" else 0
            remaining = deadline - time.monotonic() - 5
            if (
                ledger.get("stop_new_requests")
                or remaining < 1
                or ledger["requests"] >= args.max_requests
                or ledger["reported_tokens"] + ledger["unknown_usage_reserved"] + reserve
                > args.max_tokens
            ):
                return dict(model=model, status="not_attempted_budget")
            ledger["requests"] += 1
            ledger["unknown_usage_reserved"] += reserve
            save(out / "LEDGER.json", ledger)  # Write ahead; a killed request retains reserve.
        result = invoke(kind, model, min(args.request_seconds, remaining), history_reply)
        with lock:
            usage = result.get("usage")
            if (
                kind != "list"
                and isinstance(usage, dict)
                and type(usage.get("total_tokens")) is int
                and usage["total_tokens"] >= 0
            ):
                ledger["reported_tokens"] += usage["total_tokens"]
                ledger["unknown_usage_reserved"] -= reserve
                if usage["total_tokens"] > reserve:
                    result["response_status"] = result["status"]
                    result["status"] = "provider_usage_exceeded_reservation"
                    ledger["stop_new_requests"] = True
            result.update(
                model=model,
                checked_at=datetime.now(timezone.utc).isoformat(),
                profile="generic-stream512-history-v2",
                phase=kind,
                free_access="not_established",
                study_eligible=False,
            )
            save(out / f"{index:03}.json", result)
            save(out / "LEDGER.json", ledger)
        return result

    save(out / "REGISTRY.json", registry)
    catalogue = send("list", None, 0)
    if catalogue["status"] != "listed":
        save(
            out / "SUMMARY.json",
            dict(status="discovery_failed", catalogue=catalogue, ledger=ledger),
        )
        print(str(out))
        return 2
    models, missing, unmatched = select(catalogue["ids"], registry["families"])
    results = []
    def check_model(model,index):
        print(model, 'initial: starting',flush=True)
        initial=send('probe',model,2*index-1)
        print(model,'initial:',initial['status'],flush=True)
        batch=[initial]
        if args.follow_up:
            reply=initial.get('final_text')
            if initial.get('done') and initial.get('finish_reason')=='stop' and isinstance(reply,str) and reply.strip():
                print(model,'history follow-up: starting',flush=True)
                follow=send('history',model,2*index,reply)
            else:
                follow=dict(model=model,phase='history',status='not_attempted_no_complete_initial_final',study_eligible=False)
                save(out/f'{2*index:03}.json',follow)
            print(model,'history:',follow['status'],flush=True)
            batch.append(follow)
        return batch
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs=[pool.submit(check_model,model,i) for i,model in enumerate(models,1)]
        for job in as_completed(jobs):results.extend(job.result())
    report = dict(
        status="completed_smoke_checks",
        checked_at=datetime.now(timezone.utc).isoformat(),
        elapsed_s=time.monotonic() - started,
        results=sorted(results, key=lambda r: (r["model"],r.get("phase",""))),
        missing_families=missing,
        unmatched_catalogue_ids=unmatched,
        ledger=ledger,
        study_eligible=False,
        pricing_verified=False,
        old_study_budgets_unchanged=True,
    )
    save(out / "SUMMARY.json", report)
    print("Report:", out / "SUMMARY.json")
    if args.update_architecture:
        update_architecture(out, report)
    return 0


def update_architecture(out, report):
    path = ROOT / "PROMPTS (DON'T DELETE)/architecture.txt"
    text = path.read_text(encoding="utf-8")
    marker = "0. HOW TO USE AND MAINTAIN THIS DOCUMENT\n---------------------------------------------------------------------\n"
    if text.count(marker) != 1:
        raise ValueError(
            "Unknown architecture insertion anchor; results preserved, no document edit"
        )
    lines = [
        "NIM ENDPOINT HEALTH OBSERVATION " + report["checked_at"],
        "    Smoke checks only; not eligibility or guaranteed free access. Prior observations retained.",
        "    Report: " + str(out / "SUMMARY.json"),
    ]
    lines += ["    " + r["model"] + ": " + r["status"] for r in report["results"]]
    text = text.replace(marker, marker + "\n" + "\n".join(lines) + "\n\n", 1)
    temp = path.with_suffix(".txt.tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true")
    p.add_argument("--follow-up", action="store_true", help="One history request using actual completed initial reply;separate status and accounting")
    p.add_argument("--history-reply", help=argparse.SUPPRESS)
    p.add_argument("--update-architecture", action="store_true")
    p.add_argument("--key-var", choices=["NVIDIA_KEY", "BACKUP_NVIDIA_KEY"], default="NVIDIA_KEY",
                   help="Which .env key variable to use; child probes inherit it; the value is never printed")
    p.add_argument("--family", action="append", help="Restrict discovery to this exact configured family;repeat to select more")
    p.add_argument("--registry", type=Path, default=ROOT / "configs/nim_endpoint_health.json")
    p.add_argument("--output", type=Path)
    for flag in ["max-requests", "max-tokens", "max-seconds"]:
        p.add_argument("--" + flag, type=int)
    p.add_argument("--request-seconds", type=int, default=180)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--child", choices=["list", "probe", "history"], help=argparse.SUPPRESS)
    p.add_argument("--model", help=argparse.SUPPRESS)
    p.add_argument("--seconds", type=float, default=180, help=argparse.SUPPRESS)
    args = p.parse_args()
    os.environ["NIM_HEALTH_KEY_VAR"] = args.key_var
    if args.child:
        return child(args.child, args.model, args.seconds, args.history_reply)
    registry = json.loads(args.registry.read_text(encoding="utf-8"))
    if args.family:
        if any(f not in registry['families'] for f in args.family):
            p.error('--family must be present in the selected registry')
        registry=dict(registry,families=list(dict.fromkeys(args.family)))
    if 'kimi-k3.1-pro' in registry['families']:
        args.key_var='BACKUP_NVIDIA_KEY'
        os.environ['NIM_HEALTH_KEY_VAR']='BACKUP_NVIDIA_KEY'
        # Mandatory backup-only for this requested model;never silently fall back.
    if not args.run:
        print(
            json.dumps(
                dict(
                    status="offline_preview_no_network",
                    registry=registry,
                    prompt=PROMPT,
                    history_follow_up=args.follow_up,
                    endpoint=BASE,
                    workers=args.workers,
                    max_request_seconds=args.request_seconds,
                    required_run_flags=["--max-requests", "--max-tokens", "--max-seconds"],
                ),
                indent=2,
            )
        )
        return 0
    return run(args, registry)


if __name__ == "__main__":
    raise SystemExit(main())
