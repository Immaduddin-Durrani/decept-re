"""Actual HTTP roundtrip: authentication, bounded inference, dedup and shutdown."""

import ast
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import threading
import urllib.error
import urllib.request
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def servers(tmp_path):
    calls = []
    events = []
    records = {}

    class Backend(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append(body)
            response = {
                "choices": [{"message": {"content": "REMOTE_MODEL_OK"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16},
            }
            raw = json.dumps(response).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    backend = ThreadingHTTPServer(("127.0.0.1", 0), Backend)
    thread = threading.Thread(target=backend.serve_forever, daemon=True)
    thread.start()
    token = "test-token-" + "a" * 40
    gateway = module("remote_t4_gateway").Gateway(
        token,
        "model-test",
        f"http://127.0.0.1:{backend.server_address[1]}",
        lambda stage, **details: events.append((stage, details)),
        lambda name, value: records.update({name: value}),
        port=0,
    )
    gateway.start()
    try:
        yield (
            gateway,
            f"http://127.0.0.1:{gateway.server.server_address[1]}",
            token,
            calls,
            events,
            records,
        )
    finally:
        gateway.close()
        backend.shutdown()
        backend.server_close()
        thread.join(timeout=2)


def send(base, token, path, body=None):
    request = urllib.request.Request(
        base + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)


def test_auth_dedup_and_no_arbitrary_routes(servers):
    gateway, base, token, calls, events, records = servers
    with pytest.raises(urllib.error.HTTPError) as e:
        send(base, "wrong", "/ready")
    assert e.value.code == 401 and calls == []
    body = {"request_id": "12345678", "message": "Hello"}
    reply = send(base, token, "/chat", body)
    assert reply["reply"] == "REMOTE_MODEL_OK"
    assert send(base, token, "/chat", body) == reply and len(calls) == 1
    assert calls[0]["max_tokens"] == 64 and calls[0]["stream"] is False
    with pytest.raises(urllib.error.HTTPError) as e:
        send(base, token, "/chat", {"request_id": "different", "message": "Again"})
    assert e.value.code == 409 and len(calls) == 1
    with pytest.raises(urllib.error.HTTPError) as e:
        send(base, token, "/api/pull", {})
    assert e.value.code == 404
    assert send(base, token, "/shutdown", {})["status"] == "shutdown_accepted"
    assert gateway.stop.is_set()
    assert token not in json.dumps(records) and token not in json.dumps(events)


def test_windows_client_message_then_shutdown(servers, tmp_path, monkeypatch, capsys):
    gateway, base, token, calls, events, records = servers
    client = module("test_kaggle_remote_model")
    original = urllib.request.urlopen

    def routed(request, *args, **kwargs):
        if request.full_url.startswith("https://unit-test.trycloudflare.com"):
            request = urllib.request.Request(
                request.full_url.replace("https://unit-test.trycloudflare.com", base),
                data=request.data,
                headers=dict(request.header_items()),
                method=request.get_method(),
            )
        return original(request, *args, **kwargs)

    monkeypatch.setattr(urllib.request, "urlopen", routed)
    secret = tmp_path / "token.key"
    secret.write_text("REMOTE_LLM_TOKEN=" + token + "\n")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "test",
            "--url",
            "https://unit-test.trycloudflare.com",
            "--env-file",
            str(secret),
            "--output",
            str(tmp_path / "results"),
        ],
    )
    assert client.main() == 0
    output = capsys.readouterr().out
    assert (
        output.index("MESSAGE_SENT") < output.index("MODEL_REPLY") < output.index("SHUTDOWN_SENT")
    )
    assert token not in output and gateway.stop.is_set() and len(calls) == 1
    result = json.loads(next((tmp_path / "results").rglob("RESULT.json")).read_text())
    assert result["passed"] and result["shutdown_accepted"] and result["vm_booted"] is False


def test_notebook_guard_and_authenticated_pins():
    if not (ROOT / "notebooks/decept_re_remote_t4_message_test.ipynb").exists():
        pytest.skip("Private deployment notebook is generated locally from .env; excluded from Git")
    nb = json.loads((ROOT / "notebooks/decept_re_remote_t4_message_test.ipynb").read_bytes())
    code = "".join(nb["cells"][1]["source"])
    compile(code, "<notebook>", "exec")
    wanted = {"APPROVE_RUN", "QUOTA_HOURS_REMAINING", "SOURCE_B64", "SOURCE_SHA256"}
    constants = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in ast.parse(code).body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id in wanted
    }
    assert constants["APPROVE_RUN"] is False and constants["QUOTA_HOURS_REMAINING"] is None
    payload = base64.b64decode(constants["SOURCE_B64"])
    assert hashlib.sha256(payload).hexdigest() == constants["SOURCE_SHA256"]
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        proof = json.loads(z.read("SOURCE_CHECKSUMS.json"))
        assert set(proof) == set(z.namelist()) - {"SOURCE_CHECKSUMS.json"}
        for name, expected in proof.items():
            blob = z.read(name)
            assert hashlib.sha256(blob).hexdigest() == expected
            if name.endswith(".py"):
                compile(blob, name, "exec")
        config = json.loads(z.read("CONFIG.json"))
        assert (
            config["hard_cap_seconds"] == 5400
            and config["template_kwargs"]["enable_thinking"] is False
        )
        assert config["prior_gpu_campaign_floor_s"] + 5400 < config["original_campaign_cap_s"]
