"""Tiny three-process CPU smoke only; not the sealed validation grid."""

from concurrent.futures import ProcessPoolExecutor
import json
import multiprocessing
from pathlib import Path
import sys
import time
from statistical_repair_resume import input_task, load


def main():
    out = Path(sys.argv[1])
    deadline = time.monotonic()+60
    while not (out / "OWNED_JOB.json").is_file():
        if time.monotonic() >= deadline:
            raise TimeoutError("Smoke job ownership not established")
        time.sleep(.05)
    settings = load(Path(__file__).resolve().parents[2] / "configs/experiment/statistical_repair_v1.json")
    settings.update(program_counts=[15], trials=[2], simulations=16)
    source = dict(profiles=[{}, {}, {}], anchor=[.8]*3, lower_anchor=[.6]*3, episode_seconds=1800)
    with ProcessPoolExecutor(max_workers=3, mp_context=multiprocessing.get_context("spawn")) as pool:
        jobs = [pool.submit(input_task, settings, dict(source,label="smoke-"+str(i)), str(out / ("smoke-"+str(i))), deadline+60) for i in range(3)]
        results = [j.result() for j in jobs]
    (out / "SMOKE.json").write_text(json.dumps(dict(synthetic_smoke_only=True,inputs=results,model_api_calls=0,vm_launches=0)))
    return 0 if all(r["status"] == "no_feasible_candidate_meets_predeclared_targets" for r in results) else 2


if __name__ == "__main__":
    sys.exit(main())
