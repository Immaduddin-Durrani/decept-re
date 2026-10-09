"""Create an immutable two-cell notebook for the user to upload and run."""

import argparse
import base64
import hashlib
import json
import tempfile
from pathlib import Path

from ..paths import config_path, project_root
from .snapshot import create_snapshot


def create(destination, *, calibration=False):
    with tempfile.TemporaryDirectory(prefix="decept-manual-snapshot-") as temporary:
        archive = Path(temporary) / "code.bin"
        revision = create_snapshot(project_root(), archive)
        blob = archive.read_bytes()
    bootstrap = config_path("src/decept_re/kaggle/pilot_bootstrap.py").read_text()
    source = """# Fill these immediately before running; do not reuse an old quota answer.
REMAINING_GPU_HOURS = None
RESET_AND_TEAM_NOTE = "Unknown; I authorize this bounded run without reset/team details."
APPROVE_TWO_HOUR_RUN = False
if REMAINING_GPU_HOURS is None or APPROVE_TWO_HOUR_RUN is not True:
    raise ValueError("Enter fresh remaining GPU hours and approve the 2-hour maximum first.")
from datetime import datetime, timezone
launch = {
    "remaining_hours": REMAINING_GPU_HOURS,
    "asked_at": datetime.now(timezone.utc).isoformat(),
    "approved": APPROVE_TWO_HOUR_RUN,
    "budget_hours": 2.0,
    "question_override": RESET_AND_TEAM_NOTE,
    "reuse_dataset": "zalzalakhan/decept-re-serving-dac6249f36e1",
    "reuse_sha256": "dac6249f36e13f874d1f2f2074193df43f282ba1b163d2b648f28004a07929cd",
}
"""
    progress = config_path("src/decept_re/kaggle/live_progress.py").read_text()
    output_root = "/kaggle/working/baseline-debug" if calibration else "/kaggle/working"
    source += bootstrap + "\n" + progress
    source += f"\nstart = wrap_start(start, output_root={output_root!r})\n"
    source += "result = start(" + repr(base64.b64encode(blob).decode())
    source += ", " + repr(hashlib.sha256(blob).hexdigest()) + ", launch)\n"
    source += 'if result != 0:\n    raise RuntimeError("Pilot stopped; inspect saved diagnostic reports in Output.")\n'
    source += 'print("Pilot finished; inspect saved reports and results in Output.")\n'
    if calibration:
        source = source.replace("APPROVE_TWO_HOUR_RUN", "APPROVE_ONE_HOUR_RUN")
        source = source.replace("2-hour maximum", "1-hour scheduling budget")
        source = source.replace(
            '"budget_hours": 2.0,', '"budget_hours": 1.0,\n    "calibration_only": True,'
        )
    instructions = f"""# Recovered pilot with startup diagnostics
Source: `{revision}`. Estimated **30–60 minutes**, hard cap **2 hours**, 15-minute reserve.

1. Import this notebook into Kaggle. Keep it private, select **GPU T4 x2**, enable Internet.
2. Add this existing private dataset: **zalzalakhan/decept-re-serving-dac6249f36e1**.
   https://www.kaggle.com/datasets/zalzalakhan/decept-re-serving-dac6249f36e1
   Run using your zalzalakhan account. No extra dataset/upload/download is required.
3. Enter your current remaining GPU hours below, update reset/team note if known,
   and set APPROVE_TWO_HOUR_RUN=True. Run/save the notebook yourself.

Cache checks and shared-library diagnostics run before expensive isolation setup.
Then fresh isolation, two-GPU offload and JSON probes gate the 18 pilot episodes.
No expensive backend rebuild or model download fallback. Progress is printed by stage.
On failure inspect COMBINED_STATUS.json, LINKER_PREFLIGHT.json, SERVER_STARTUP.json,
server-0.log/server-1.log, MODEL_PROBE.json and SERVING_BUILD_STATUS.json in Output.
Partial reports/results are packaged in pilot-results.zip. Never treat the CPU validator's
gpu_enabled=false field as proof that Kaggle lacks GPUs; inspect serving reports.
You monitor the run and send the final results. No automatic freeze or next run.
"""
    if calibration:
        instructions = instructions.replace("30–60 minutes", "20–35 minutes")
        instructions = instructions.replace("hard cap **2 hours**", "scheduling budget **1 hour**")
        instructions = instructions.replace("APPROVE_TWO_HOUR_RUN", "APPROVE_ONE_HOUR_RUN")
        instructions = instructions.replace("18 pilot episodes", "six B0 calibration episodes")
        instructions += (
            "\nCorrected shared tool contract; unchanged difficulty and episode budgets.\n"
        )
        instructions += (
            "Results are isolated in /kaggle/working/baseline-debug; prior outputs are preserved.\n"
        )
        instructions += (
            "Fresh QEMU validation/image builds remain necessary for the changed runtime.\n"
        )
        instructions += "Budget failures save exact counts in budget-diagnostics/*.json.\n"
        instructions += "The scheduling budget is not an external wall-clock kill switch.\n"
    notebook = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}
        },
        "cells": [
            {
                "id": "instructions",
                "cell_type": "markdown",
                "metadata": {},
                "source": instructions.splitlines(keepends=True),
            },
            {
                "id": "run",
                "cell_type": "code",
                "metadata": {},
                "execution_count": None,
                "outputs": [],
                "source": source.splitlines(keepends=True),
            },
        ],
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(notebook, indent=1), encoding="utf-8")
    print(json.dumps({"notebook": str(destination), "source_commit": revision, "cells": 2}))
    return notebook


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="data/manual-notebook/decept_re_debug_pilot.ipynb")
    parser.add_argument("--baseline-only", action="store_true")
    args = parser.parse_args()
    create(config_path(args.output), calibration=args.baseline_only)


if __name__ == "__main__":
    main()
