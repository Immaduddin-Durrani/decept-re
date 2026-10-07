"""Merge manifest-matched outcomes and write answer-free Tier 1 statistics."""

import argparse
import json

from ..config import config_hash, load_config, reject_secret_values
from ..orchestration.merge import merge_results
from ..orchestration.storage import atomic_json, read_results
from ..paths import config_path
from ..schemas import ManifestRow, ProjectConfig
from .bootstrap import deception_metrics
from .metrics import success_rates


def analyze(manifest, rows, settings, *, allow_incomplete=False):
    merged, missing, pending = merge_results(manifest, rows)
    if (missing or pending) and not allow_incomplete:
        raise ValueError(
            "Incomplete experiment; rerun infrastructure/missing cells or request an exploratory report."
        )
    report = deception_metrics(merged, settings)
    report.update(
        {
            "exploratory": bool(missing or pending),
            "missing_episode_ids": missing,
            "pending_episode_ids": pending,
            "success_rates": success_rates(merged, include_resumed=settings.include_resumed),
        }
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--results", action="append", required=True)
    parser.add_argument("--base", default="configs/base.yaml")
    parser.add_argument("--hardware")
    parser.add_argument("--model")
    parser.add_argument("--experiment")
    parser.add_argument("--config-json", help="Saved run configuration, including sandbox identity")
    parser.add_argument("--output", required=True)
    parser.add_argument("--allow-incomplete", action="store_true")
    parser.add_argument(
        "--exclude-resumed", action="store_true", help="Explicit sensitivity analysis"
    )
    args = parser.parse_args()
    try:
        if args.config_json:
            if args.hardware or args.model or args.experiment:
                raise ValueError("Use saved configuration or YAML layers, not both.")
            data = json.loads(config_path(args.config_json).read_bytes())
            reject_secret_values(data)
            config = ProjectConfig.model_validate(data)
        else:
            if not all((args.hardware, args.model, args.experiment)):
                raise ValueError("Provide all YAML layers or a saved configuration.")
            config = load_config(
                config_path(args.base),
                hardware=config_path(args.hardware),
                model=config_path(args.model),
                experiment=config_path(args.experiment),
            ).config
        manifest = [
            ManifestRow.model_validate_json(line)
            for line in config_path(args.manifest).read_bytes().splitlines()
        ]
        if not manifest or {r.config_hash for r in manifest} != {config_hash(config)}:
            raise ValueError("Manifest/config identity mismatch.")
        rows = [r for path in args.results for r in read_results(config_path(path))]
        output = config_path(args.output)
        if output.exists():
            raise ValueError("Output already exists; choose a new report artifact.")
        settings = config.analysis
        if args.exclude_resumed:
            settings = settings.model_copy(update={"include_resumed": False})
        report = analyze(manifest, rows, settings, allow_incomplete=args.allow_incomplete)
        report["analysis_settings"] = settings.model_dump(mode="json")
        report["resumed_sensitivity_analysis"] = args.exclude_resumed
        atomic_json(output, report)
        print(json.dumps({"metrics": len(report["metrics"]), "exploratory": report["exploratory"]}))
    except (OSError, ValueError):
        parser.exit(
            1,
            "Analysis failed; check configuration identity, complete manifest/results and output path.\n",
        )


if __name__ == "__main__":
    main()
