"""Build a minimal, CPU-only notebook without touching existing notebooks."""

import ast
import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
NOTEBOOK = ROOT / "notebooks/decept_re_tcg_ghidra_debug.ipynb"
SOURCE_FILES = [
    "src/decept_re/__init__.py",
    "src/decept_re/paths.py",
    "src/decept_re/harness/__init__.py",
    "src/decept_re/harness/sandbox.py",
    "src/decept_re/harness/vm.py",
    "src/decept_re/harness/linux_vm.py",
    "scripts/kaggle_ghidra_debug_host.py",
    "scripts/kaggle_ghidra_debug_guest.py",
    "configs/sandbox/linux.json",
]


def guest_hashes(base):
    from kaggle_ghidra_debug_guest import FILES

    wanted = {"runtime" + p: p for p in FILES}
    result = {}
    with gzip.open(base, "rb") as f:
        while True:
            header = f.read(110)
            if len(header) != 110 or header[:6] != b"070701":
                raise ValueError("Invalid pinned CPIO")
            fields = [int(header[6 + i * 8 : 14 + i * 8], 16) for i in range(13)]
            size, namesize = fields[6], fields[11]
            name = f.read(namesize)[:-1].decode().removeprefix("./")
            f.read(-(110 + namesize) % 4)
            h = hashlib.sha256() if name in wanted else None
            left = size
            while left:
                b = f.read(min(left, 1024 * 1024))
                if not b:
                    raise ValueError("Truncated CPIO")
                left -= len(b)
                if h is not None:
                    h.update(b)
            f.read(-size % 4)
            if h is not None:
                result[wanted[name]] = {"bytes": size, "sha256": h.hexdigest()}
            if name == "TRAILER!!!":
                break
    if len(result) != len(wanted):
        raise ValueError("Missing expected Java/Ghidra files")
    return result


def build():
    from decept_re.kaggle.local_linux import fresh_easy_binary

    publication = ROOT / "data/nim-rich-kaggle-publication/assets"
    # Use the authenticated successful-baseline notebook asset constants.
    from build_kaggle_candidate_compatibility_notebook import original_payload

    _, baseline_manifest = original_payload()
    needed = {k: baseline_manifest[k] for k in ("rich-base.bin", "rich-kernel", "base-elf.bin")}
    archive = (
        ROOT
        / "data/kaggle-pilot-results/nim-easy-positive-v4-review/nim-matrix-8bc3b680f1915239/nim-matrix-results.zip"
    )
    with zipfile.ZipFile(archive) as z:
        binary = z.read("binaries/linux-positive-easy-001/program")
        identity = json.loads(z.read("BASELINE_BINARY_IDENTITY.json"))
    if hashlib.sha256(binary).hexdigest() != identity["hashes"]["linux-positive-easy-001"]:
        raise ValueError("Original binary identity mismatch")
    binary = fresh_easy_binary(binary, {"program_id": "easy-fresh-001", "seed": 90601})
    target = "93e64606f2d7d44edba4c2459dfb14ba933e70adeaa8cfa2fbf7dae8eb36e6c3"
    if hashlib.sha256(binary).hexdigest() != target:
        raise ValueError("Fresh binary mismatch")
    # No broad package imports or pip installation needed on Kaggle: snapshot only the
    # audited image-patching function, original readOnly wrapper and stdlib VM transport.
    code = (ROOT / "src/decept_re/kaggle/local_linux.py").read_text()
    nodes = ast.parse(code).body
    picked = []
    for node in nodes:
        if isinstance(node, ast.FunctionDef) and node.name == "stream_target_image":
            picked.append(ast.get_source_segment(code, node))
        elif isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "GHIDRA_READONLY_WRAPPER" for t in node.targets
        ):
            picked.insert(0, ast.get_source_segment(code, node))
    if len(picked) != 2:
        raise ValueError("Image helper extraction mismatch")
    image_helper = "import gzip, json, hashlib\n" + "\n\n".join(picked) + "\n"
    # Fresh-cache production options are never used by this diagnostic image.
    image_helper = image_helper.replace(
        "    wrapper = GHIDRA_FRESH_CACHE_WRAPPER if ghidra_fresh_cache else GHIDRA_READONLY_WRAPPER",
        "    if ghidra_fresh_cache: raise ValueError('Diagnostic image retains original wrapper')\n    wrapper = GHIDRA_READONLY_WRAPPER",
    )
    contents = {p: (ROOT / p).read_bytes() for p in SOURCE_FILES}
    contents["scripts/debug_image.py"] = image_helper.encode()
    contents["easy-fresh-001.elf"] = binary
    contents["DEBUG_INPUTS.json"] = json.dumps(
        {
            "version": "tcg-ghidra-debug-v1",
            "assets": needed,
            "binary_sha256": target,
            "seed": 90601,
            "program_id": "easy-fresh-001",
            "guest_files": guest_hashes(publication / "rich-base.bin"),
            "original_local_linux_source_sha256": hashlib.sha256(code.encode()).hexdigest(),
        },
        indent=2,
    ).encode()
    contents["SOURCE_CHECKSUMS.json"] = json.dumps(
        {p: hashlib.sha256(b).hexdigest() for p, b in contents.items()}, sort_keys=True
    ).encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for p, b in sorted(contents.items()):
            z.writestr(p, b)
    payload = buffer.getvalue()
    launcher = (ROOT / "scripts/tcg_ghidra_debug_notebook_runtime.py").read_text()
    run_code = (
        f"APPROVE_RUN = False\nSOURCE_B64 = {base64.b64encode(payload).decode()!r}\nSOURCE_SHA256 = {hashlib.sha256(payload).hexdigest()!r}\n"
        + launcher
    )
    compile(run_code, "<notebook>", "exec")
    notebook = {
        "cells": [
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": [
                    "# TCG Ghidra focused diagnostics\n",
                    "Private, **Accelerator None**, Internet ON for QEMU installation only. No secret or model download needed. Existing rich-assets dataset attached. Set `APPROVE_RUN=True`, then Run All.\n",
                    "Three separate fresh VMs: current fresh-cache baseline, original shared-cache behavior, then fresh-cache `-Xint`. Script loading runs twice without analysis first, followed by file integrity, independent compiler and two full decompilations. Java errors are recorded and comparisons continue; failed isolation blocks execution.\n",
                    "Original base/kernel/ELF, one vCPU, 4 GiB guest, 10 GiB host address cap, 2 GiB command memory, 600s boot and 900s command boundaries. Diagnostic probe caps: script 360s, compiler 240s, full 750s; VM lifetime up to 3600s rather than original 1800s to fit comparisons.\n",
                    "Estimate **45–100 minutes**, hard notebook cap **2 hours**, with time reserved for reports. First script compiler reached after one boot; no Python-library or unrelated-tool gates. No guarantee of reproducing an intermittent failure or proving a fix.\n",
                    "Compact console; full bounded JVM exception/class-loading/verification/JIT/GC logs, Ghidra logs, process snapshots, integrity/CRC receipts and crash reports in `/kaggle/working/tcg-ghidra-debug-results.zip` plus `.sha256`. Reports checkpoint after each probe. Download before ending the session.\n",
                    "Session restart reruns diagnostics in fresh VMs; existing diagnostic reports are kept under separate output names. No model checkpoints or mutable VM state are restored.\n",
                ],
            },
            {
                "cell_type": "code",
                "metadata": {},
                "execution_count": None,
                "outputs": [],
                "source": run_code.splitlines(keepends=True),
            },
        ],
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    NOTEBOOK.write_text(json.dumps(notebook, indent=1) + "\n", encoding="utf-8")
    if NOTEBOOK.stat().st_size > 1_000_000:
        raise ValueError("Notebook payload too large")
    print(
        json.dumps(
            {
                "notebook": str(NOTEBOOK),
                "bytes": NOTEBOOK.stat().st_size,
                "source_sha256": hashlib.sha256(payload).hexdigest(),
                "files": len(contents),
                "guest_integrity_files": 7,
            }
        )
    )


if __name__ == "__main__":
    build()
