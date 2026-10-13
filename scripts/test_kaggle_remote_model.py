"""One authenticated model message, visible reply and shutdown. No VM or tools."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import time
import urllib.error
import urllib.request
import uuid


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    url = args.url.strip().rstrip("/")
    if not re.fullmatch(r"https://[a-z0-9-]+\.trycloudflare\.com", url):
        raise ValueError("Use the exact HTTPS trycloudflare URL printed at READY")
    from dotenv import dotenv_values

    token = (
        dotenv_values(args.env_file, encoding="utf-8-sig", interpolate=False).get(
            "REMOTE_LLM_TOKEN"
        )
        or ""
    ).strip()
    if len(token) < 32 and token != "zalzalakhan":
        raise ValueError("Access token missing or too short")
    out = args.output / str(time.time_ns())
    out.mkdir(parents=True)
    started = time.monotonic()
    record = {"purpose": "api-connectivity-only", "vm_booted": False, "url": url, "passed": False}

    def save(name, value):
        (out / name).write_text(json.dumps(value, indent=2), encoding="utf-8")

    def event(stage, **details):
        row = {"elapsed_s": round(time.monotonic() - started, 1), "stage": stage, **details}
        with (out / "PROGRESS.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        print(f"{row['elapsed_s']:.0f}s | {stage} | " + json.dumps(details), flush=True)

    def request(path, body=None):
        req = urllib.request.Request(
            url + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=90) as response:
            raw = response.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise ValueError("Response exceeds test bound")
            return json.loads(raw)

    authenticated = False
    try:
        event("CHECKING_READY", url=url)
        health = request("/ready")
        save("READY.json", health)
        if health.get("status") != "ready":
            raise ValueError("Notebook not ready")
        authenticated = True
        event("REMOTE_READY", model=health.get("model"))
        message = "Hello. Reply with exactly REMOTE_MODEL_OK to confirm you received this message."
        body = {"request_id": str(uuid.uuid4()), "message": message}
        save("REQUEST.json", body)
        event("MESSAGE_SENT", to_model=health.get("model"), message=message, request_id=body["request_id"])
        reply = request("/chat", body)
        save("RESPONSE.json", reply)
        text = reply.get("reply")
        if (
            reply.get("request_id") != body["request_id"]
            or reply.get("model") != health.get("model")
            or not isinstance(text, str)
            or not text.strip()
        ):
            raise ValueError("Missing or mismatched model reply")
        event(
            "MODEL_REPLY",
            from_model=reply.get("model"),
            request_id=body["request_id"],
            reply=text[:1000],
            usage=reply.get("usage"),
            finish_reason=reply.get("finish_reason"),
        )
        record.update(
            passed=True,
            model=reply["model"],
            reply=text,
            expected_marker_present="REMOTE_MODEL_OK" in text,
            usage=reply.get("usage"),
        )
        event("COMMUNICATION_PASS", expected_marker_present=record["expected_marker_present"])
    except Exception as error:
        detail = str(error).replace(token, "[REDACTED]")[:500]
        if isinstance(error, urllib.error.HTTPError):
            detail += " | " + error.read(1000).decode("utf-8", errors="replace").replace(token, "[REDACTED]")
        record.update(error_type=type(error).__name__, error=detail, http_status=getattr(error, "code", None))
        event(
            "COMMUNICATION_FAILED",
            error_type=type(error).__name__,
            error=detail,
            http_status=getattr(error, "code", None),
        )
    finally:
        if authenticated:
            try:
                event("SHUTDOWN_SENT")
                ack = request("/shutdown", {})
                save("SHUTDOWN.json", ack)
                record["shutdown_accepted"] = ack.get("status") == "shutdown_accepted"
                event("SHUTDOWN_ACCEPTED", accepted=record["shutdown_accepted"])
            except Exception as error:
                record["shutdown_accepted"] = False
                event(
                    "SHUTDOWN_NOT_CONFIRMED",
                    error_type=type(error).__name__,
                    error=str(error).replace(token, "[REDACTED]")[:500],
                    fallback="Notebook idle/hard cap will stop serving; check Kaggle.",
                )
        else:
            event(
                "SHUTDOWN_SKIPPED",
                reason="Authentication/ready not confirmed; notebook idle cap remains active.",
            )
        record["elapsed_s"] = round(time.monotonic() - started, 2)
        save("RESULT.json", record)
        proof = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()
        }
        save("CHECKSUMS.json", proof)
        event("RESULTS_SAVED", path=str(out / "RESULT.json"), passed=record["passed"])
    return 0 if record["passed"] and record.get("shutdown_accepted") else 1


if __name__ == "__main__":
    raise SystemExit(main())
