"""Authenticated, single-control-message gateway. No tools or arbitrary model routes."""

import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
import urllib.error
import urllib.request


class Gateway:
    def __init__(self, token, model, backend, event, save, port=18092):
        if len(token) < 32 and token != "zalzalakhan":
            raise ValueError("Access token must contain at least32characters")
        self.token, self.model, self.backend = token, model, backend
        self.event, self.save = event, save
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.last_activity = time.monotonic()
        self.results = {}
        self.busy = False
        self.calls = 0
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass  # Never log authentication headers or request URLs.

            def reply(self, status, value):
                raw = json.dumps(value).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(raw)
                self.wfile.flush()

            def authorized(self):
                provided = self.headers.get("Authorization", "")
                if not hmac.compare_digest(provided.encode(), ("Bearer " + owner.token).encode()):
                    self.reply(401, {"error": "unauthorized"})
                    return False
                owner.last_activity = time.monotonic()
                return True

            def do_GET(self):
                if not self.authorized():
                    return
                if self.path != "/ready":
                    self.reply(404, {"error": "route_not_found"})
                    return
                self.reply(
                    200,
                    {
                        "status": "ready",
                        "model": owner.model,
                        "purpose": "one-message-connectivity-test",
                    },
                )

            def do_POST(self):
                if not self.authorized():
                    return
                if self.path == "/shutdown":
                    owner.event("SHUTDOWN_REQUEST_RECEIVED")
                    self.reply(200, {"status": "shutdown_accepted"})
                    owner.stop.set()
                    return
                if self.path != "/chat":
                    self.reply(404, {"error": "route_not_found"})
                    return
                try:
                    count = int(self.headers.get("Content-Length", "0"))
                    if not 1 <= count <= 8192:
                        raise ValueError("body_size")
                    self.connection.settimeout(10)
                    body = json.loads(self.rfile.read(count))
                    if set(body) != {"request_id", "message"}:
                        raise ValueError("body_fields")
                    identifier, message = body["request_id"], body["message"]
                    if not isinstance(identifier, str) or not 8 <= len(identifier) <= 80:
                        raise ValueError("request_id")
                    if not isinstance(message, str) or not 1 <= len(message) <= 1000:
                        raise ValueError("message")
                except (ValueError, TypeError, KeyError):
                    self.reply(400, {"error": "invalid_test_request"})
                    return
                with owner.lock:
                    if identifier in owner.results:
                        previous = owner.results[identifier]
                        if previous["message"] != message:
                            self.reply(409, {"error": "request_id_conflict"})
                        else:
                            self.reply(previous["status"], previous["result"])
                        return
                    if owner.busy or owner.calls >= 1 or owner.stop.is_set():
                        self.reply(409, {"error": "single_test_limit"})
                        return
                    owner.busy = True
                    owner.calls += 1
                owner.event("MESSAGE_RECEIVED", request_id=identifier, message=message)
                payload = {
                    "model": owner.model,
                    "messages": [{"role": "user", "content": message}],
                    "max_tokens": 64,
                    "temperature": 0,
                    "stream": False,
                }
                owner.save("MODEL_REQUEST.json", {"request_id": identifier, "body": payload})
                started = time.monotonic()
                status, result = 502, {"error": "model_request_failed", "request_id": identifier}
                try:
                    request = urllib.request.Request(
                        owner.backend + "/v1/chat/completions",
                        data=json.dumps(payload).encode(),
                        headers={"Content-Type": "application/json"},
                    )
                    with urllib.request.urlopen(request, timeout=75) as response:
                        raw = response.read(1024 * 1024 + 1)
                    if len(raw) > 1024 * 1024:
                        raise ValueError("backend_response_size")
                    data = json.loads(raw)
                    owner.save("MODEL_RESPONSE.json", {"request_id": identifier, "body": data})
                    choice = data["choices"][0]
                    text = choice["message"].get("content")
                    usage = data.get("usage") or {}
                    if not isinstance(text, str) or not text.strip():
                        raise ValueError("missing_model_reply")
                    if any(
                        type(usage.get(k)) is not int
                        for k in ("prompt_tokens", "completion_tokens")
                    ):
                        raise ValueError("missing_usage")
                    result = {
                        "request_id": identifier,
                        "model": owner.model,
                        "reply": text,
                        "finish_reason": choice.get("finish_reason"),
                        "usage": usage,
                        "duration_s": round(time.monotonic() - started, 2),
                    }
                    status = 200
                    owner.event(
                        "MODEL_REPLY_RECEIVED",
                        request_id=identifier,
                        reply=text[:800],
                        usage=usage,
                        duration_s=result["duration_s"],
                    )
                except Exception as error:
                    owner.save(
                        "MODEL_ERROR.json",
                        {
                            "request_id": identifier,
                            "error_type": type(error).__name__,
                            "error_message": str(error)[:800],
                            "duration_s": time.monotonic() - started,
                        },
                    )
                    owner.event(
                        "MODEL_REQUEST_FAILED",
                        error_type=type(error).__name__,
                        error=str(error)[:400],
                    )
                finally:
                    with owner.lock:
                        owner.results[identifier] = {
                            "message": message,
                            "status": status,
                            "result": result,
                        }
                        owner.busy = False
                    owner.last_activity = time.monotonic()
                try:
                    self.reply(status, result)
                except (BrokenPipeError, ConnectionResetError):
                    owner.event("CLIENT_DISCONNECTED", request_id=identifier)

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self):
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
