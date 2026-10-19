"""Prepare or launch exactly one prospectively declared Super clean replacement."""

import argparse
from pathlib import Path
import sys
import traceback
import high_pipeline as original
from high_replacement_policy import PREVIOUS, PLAN, REVIEW_RESERVE_SECONDS, checkpoint, amendment


def reviewed_continuation(plan, allowed, previous):
    c = plan["continuation"]
    if (
        Path(c["previous"]).resolve() != Path(previous).resolve()
        or original.load(allowed / "ALLOWANCE.json") != c["original_allowance"]
        or original.SHA(allowed / "ALLOWANCE.json") != c["allowance_sha256"]
        or c["charged_s"] != c["original_allowance"]["elapsed_s"] + REVIEW_RESERVE_SECONDS
    ):
        raise ValueError("Allowance changed; review again without resetting or replaying")
    return c["charged_s"]


def prepare(args):
    from serving_validation import imports
    from qualification_pipeline import historical_inventory, assert_disjoint

    previous = args.inputs / PREVIOUS
    old = original.sealed_plan(previous / "PLAN.json")
    original.verify_files(old["protected_sha256"])
    args.root = Path(old["code_root"])
    imports(args.root, args.inputs)
    original.dependencies(args.root)
    if original.screen.active_qemu():
        raise RuntimeError("A guest is active; preserve it")
    allowance = previous.parent / "ALLOWANCE.json"
    clock, usage, rows, excluded = checkpoint(previous, allowance)
    plan = amendment(old, rows, excluded)
    history = historical_inventory([args.inputs / "data", args.root / "data"])
    assert_disjoint(plan["clean_programs"], history, [])
    plan["historical_binary_hashes"] = history["binary_hashes"]
    plan["historical_answer_hashes"] = history["answer_hashes"]
    plan["initial_api_ledger"] = usage
    plan["continuation"] = dict(
        previous=str(previous),
        original_allowance=clock,
        allowance_sha256=original.SHA(allowance),
        charged_s=clock["elapsed_s"] + REVIEW_RESERVE_SECONDS,
        diagnostic_charge_s=REVIEW_RESERVE_SECONDS,
        reason="User-authorized one fresh replacement; original NA preserved and all usage carried forward",
        base_metadata=str(args.inputs / "data/tier0-high-qualification/diagnostics/recovered-metadata-v1"),
        completed_episodes=12,
        clean_episodes_unattempted=1,
        retained_base_images=2,
        episode_replay=False,
        original_budget_reset=False,
    )
    sources = dict(plan["prepared_source_sha256"])
    for relative in [
        "tools/route_screen/high_replacement_policy.py",
        "tools/route_screen/high_replacement_resume.py",
        "tools/route_screen/high_replacement_runtime.py",
        "scripts/deploy_and_monitor_super_replacement.ps1",
    ]:
        p = args.inputs / relative
        sources[str(p)] = original.SHA(p)
    plan["prepared_source_sha256"] = sources
    pins = dict(plan["protected_sha256"])
    pins.update(sources)
    pins.update(history["files"])
    pins.update({str(p): original.SHA(p) for p in previous.rglob("*") if p.is_file()})
    for role in ["analysis", "oracle"]:
        path = Path(plan["continuation"]["base_metadata"]) / f"BASE-{role}.json"
        metadata = original.load(path)
        expected = plan["environment"]["environment"]["screened_base_hashes"][role]
        if metadata["base_sha256"] != expected or original.SHA(Path(metadata["base_path"])) != expected:
            raise ValueError("Canonical base differs from qualified identity")
        pins[str(path)] = original.SHA(path)
        pins[metadata["base_path"]] = expected
    # The compiler is reused offline; pin its exact lock and canonical packages.
    lock = args.inputs / "data/nim-local-linux/scaffold-transfer-assets-v2/COMPILER_LOCK.json"
    pins[str(lock)] = original.SHA(lock)
    cache = args.inputs / "data/nim-local-linux/cue-materials-v1/attempt-003/compiler-cache"
    for package in original.load(lock)["packages"]:
        path = cache / (package["Package"] + ".deb")
        if original.SHA(path) != package["SHA256"]:
            raise ValueError("Offline compiler package differs from lock")
        pins[str(path)] = package["SHA256"]
    plan["protected_sha256"] = pins
    original.verify_files(pins)
    if original.load(allowance) != clock:
        raise ValueError("Allowance changed during preparation")
    args.plan.parent.mkdir(parents=True, exist_ok=False)
    original.SAVE(args.plan, plan)
    args.plan.with_suffix(".sha256").write_text(original.SHA(args.plan) + "\n")
    original.SAVE(args.plan.parent / "PREDECLARATION.json", dict(
        amendment=plan["replacement_amendment"],
        eligibility_inclusion_profiles=plan["eligibility_inclusion_profiles"],
        original_na_excluded_profile=plan["excluded_original_profile"],
        before_new_binary_generation=True,
        before_new_model_requests=True,
        prior_usage=usage,
        charged_s=plan["continuation"]["charged_s"],
        residual_s=28800-plan["continuation"]["charged_s"],
        remaining_campaign_requests=1440-usage["requests"],
        remaining_campaign_tokens=3000000-usage["tokens"]-usage["unknown_usage_reserved"],
        frozen=False, tier1_authorized=False,
    ))
    print("Prepared, not launched:", args.plan, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for name in ["prepare", "run", "worker"]:
        modes.add_argument("--" + name, action="store_true")
    parser.add_argument("--inputs", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    args.inputs = args.inputs.resolve()
    args.plan = args.plan or args.inputs / PLAN
    if args.prepare:
        return prepare(args) or 0
    if args.output is None:
        parser.error("--output required")
    plan = original.sealed_plan(args.plan)
    args.root = Path(plan["code_root"])
    args.continue_from = Path(plan["continuation"]["previous"])
    args.continuation_validator = reviewed_continuation
    args.worker_entry = "high_replacement_resume.py"
    if (plan["version"] != original.VERSION or plan["phase"] != "qualification"
        or str(args.inputs) != plan["inputs"] or len(plan["cases"]) != 1
        or plan["replacement_amendment"]["version"] != "super-clean-replacement-v1"):
        raise ValueError("Wrong replacement plan identity")
    try:
        original.verify_authorization(args, plan)
        authorization = original.load(args.output / "AUTHORIZATION.json")
        if (authorization.get("replacement_authorized") is not True
            or authorization.get("fresh_available_requests", 0) < 120
            or authorization.get("fresh_available_tokens", 0) < 250000):
            raise ValueError("Confirm the replacement workload and currently available quota at launch")
        if args.worker:
            from high_replacement_runtime import worker
            return worker(args)
        return original.supervise(args)
    except BaseException as error:
        if args.output.is_dir():
            (args.output / "RUNNER_ERROR.log").write_text(traceback.format_exc())
            if not (args.output / "SUMMARY.json").exists():
                original.SAVE(args.output / "SUMMARY.json", dict(status="continuation_stopped", error=str(error), study_ready=False))
        print(type(error).__name__ + ": " + str(error), flush=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
