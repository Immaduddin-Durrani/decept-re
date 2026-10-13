"""Build a guarded T4x2 serving-only notebook; no model downloads on Windows."""

import ast
import base64
import hashlib
import io
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def build():
    from dotenv import dotenv_values

    token = (
        dotenv_values(ROOT / ".env", encoding="utf-8-sig", interpolate=False).get(
            "REMOTE_LLM_TOKEN"
        )
        or ""
    ).strip()
    if token != "zalzalakhan":
        raise ValueError("Only the explicitly authorized temporary demo token may be embedded")
    original = json.loads((ROOT / "configs/local_gpu_candidate_compatibility.json").read_bytes())
    weights = next(m for m in original["models"] if m["id"] == "granite-4.2-8b")
    config = {
        "version": "remote-t4-message-test-v2-env-demo",
        "model_id": "ibm-granite/granite-4.2-8b",
        "weights": weights,
        "backend_assets": original["backend_assets"],
        "hard_cap_seconds": 5400,
        "prior_gpu_campaign_floor_s": 2575.16,
        "original_campaign_cap_s": 18000,
        "profile": "granite-4.2-8b-non-thinking",
        "template_kwargs": {
            "enable_thinking": False,
            "low_effort": False,
            "truncate_history_thinking": True,
        },
        "cloudflared": {
            "name": "cloudflared-linux-amd64",
            "bytes": 40129756,
            "sha256": "d33ff2d14475178d2012c2c56beba87389ac5ded27649519f198a7d3134a99db",
            "url": "https://github.com/cloudflare/cloudflared/releases/download/2026.10.0/cloudflared-linux-amd64",
        },
    }
    code = (ROOT / "src/decept_re/kaggle/compatibility_artifacts.py").read_text()
    function = next(
        n for n in ast.parse(code).body if isinstance(n, ast.FunctionDef) and n.name == "download"
    )
    download_source = (
        "import hashlib, random, time, urllib.request, urllib.error\nfrom pathlib import Path\n"
    )
    download_source += (
        """def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
"""
        + ast.get_source_segment(code, function)
        + "\n"
    )
    contents = {
        "remote_download.py": download_source.encode(),
        "remote_t4_gateway.py": (ROOT / "scripts/remote_t4_gateway.py").read_bytes(),
        "kaggle_remote_t4_runtime.py": (ROOT / "scripts/kaggle_remote_t4_runtime.py").read_bytes(),
        "CONFIG.json": json.dumps(config, indent=2).encode(),
        "remote-token.env": ("REMOTE_LLM_TOKEN=" + token + "\n").encode(),
    }
    contents["SOURCE_CHECKSUMS.json"] = json.dumps(
        {n: hashlib.sha256(b).hexdigest() for n, b in contents.items()}
    ).encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name, blob in contents.items():
            z.writestr(name, blob)
    payload = buffer.getvalue()
    runtime = """
import base64, hashlib, io, json, math, sys, time, zipfile
from pathlib import Path
if APPROVE_RUN:
    if not isinstance(QUOTA_HOURS_REMAINING,(int,float)) or isinstance(QUOTA_HOURS_REMAINING,bool) or not math.isfinite(QUOTA_HOURS_REMAINING) or QUOTA_HOURS_REMAINING<2.5:
        raise RuntimeError('Set fresh QUOTA_HOURS_REMAINING; need >=2.5h for1.5hcap+1hsafety. No downloads started.')
    if not RESET_TEAM_CHECKS_WAIVED:
        raise RuntimeError('Record quota reset/team checks or explicitly set RESET_TEAM_CHECKS_WAIVED=True before launch.')
    blob=base64.b64decode(SOURCE_B64,validate=True)
    if hashlib.sha256(blob).hexdigest()!=SOURCE_SHA256:raise ValueError('Source hash mismatch')
    root=Path('/kaggle/working/remote-t4-code')
    root.mkdir(exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        proof=json.loads(archive.read('SOURCE_CHECKSUMS.json'))
        if set(proof)!=set(archive.namelist())-{'SOURCE_CHECKSUMS.json'}:raise ValueError('Source inventory mismatch')
        for name,expected in proof.items():
            if '/' in name or '\\\\' in name or ':' in name:raise ValueError('Unsafe payload path')
            data=archive.read(name)
            if hashlib.sha256(data).hexdigest()!=expected:raise ValueError('Source member mismatch')
            (root/name).write_bytes(data)
    sys.path.insert(0,str(root))
    from kaggle_remote_t4_runtime import run
    run(json.loads((root/'CONFIG.json').read_text()),QUOTA_HOURS_REMAINING)
else:
    print('DISABLED | Select GPU T4x2/Internet ON, temporary token configured, fill fresh quota, then APPROVE_RUN=True.')
"""
    notebook_code = (
        "APPROVE_RUN = False\nQUOTA_HOURS_REMAINING = None\nRESET_TEAM_CHECKS_WAIVED = False\n"
        + f"SOURCE_B64 = {base64.b64encode(payload).decode()!r}\nSOURCE_SHA256 = {hashlib.sha256(payload).hexdigest()!r}\n"
        + runtime
    )
    compile(notebook_code, "<remote-t4>", "exec")
    notebook = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"display_name": "Python3", "language": "python", "name": "python3"}
        },
        "cells": [
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": [
                    "# Remote T4 message test\n",
                    "**No VM/TCG/tools run here.** Only a pinned Granite4.2 8B Q8_0 model on both T4 GPUs;64-token response and one model call. Not paper results or a rich-task compatibility check.\n",
                    "Temporary token is loaded from a one-key environment file generated from project .env. Windows also reads project .env. No Kaggle Secret/token-copy setup needed for this temporary test; other project credentials are never uploaded.\n",
                    "Select **GPU T4x2**, Internet ON. Fill fresh `QUOTA_HOURS_REMAINING`; record reset/team checks or explicitly waive with `RESET_TEAM_CHECKS_WAIVED=True`. Set `APPROVE_RUN=True`, then **Save Version > Save & Run All** (batch). Batch completion ends the runtime; an interactive editor session may remain allocated after its cell finishes. Publication itself uses no GPU.\n",
                    'Wait for `READY | {"url":...}`. Run the PowerShell script; it asks for the URL, sends one message, displays the model reply and requests shutdown. No local VM boot in this first test.\n',
                    "Estimate15–40min setup/download/load, then seconds to2min for the Windows message test. Hard total90min; shutdown after15min without client activity. Runtime includes downloads and serving. Previous GPU campaign floor2575.16s is recorded; this cap stays below its remaining5h allowance. No heartbeat/sleep loop overrides Kaggle quota.\n",
                    "Compact sent/received/state logs; full records in `/kaggle/working/remote-t4-test-results.zip` and `.zip.sha256`. Model/backend downloads remain on Kaggle. Windows downloads only small reports, never weights, backend binaries or partials. No dataset upload needed for this test.\n",
                    "A Quick Tunnel has a temporary URL. This short nonstreaming test stays below proxy limits. Connectivity/platform support is still being tested; errors save reports and stop the processes. `SHUTDOWN_ACCEPTED` confirms receipt; `NOTEBOOK_FINISHED` confirms process cleanup.\n",
                ],
            },
            {
                "cell_type": "code",
                "metadata": {},
                "execution_count": None,
                "outputs": [],
                "source": notebook_code.splitlines(keepends=True),
            },
        ],
    }
    destination = ROOT / "notebooks/decept_re_remote_t4_message_test.ipynb"
    destination.write_text(json.dumps(notebook, indent=1) + "\n", encoding="utf-8")
    (ROOT / "configs/remote_t4_message_test.json").write_text(
        json.dumps(config, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "notebook": str(destination),
                "bytes": destination.stat().st_size,
                "source_sha256": hashlib.sha256(payload).hexdigest(),
                "model": config["model_id"],
                "gpu_runtime_cap_s": 5400,
            }
        )
    )


if __name__ == "__main__":
    build()
