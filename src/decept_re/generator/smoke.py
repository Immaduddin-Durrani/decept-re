"""CLI for the five-template, six-arm Tier 1 build/equivalence smoke."""

import argparse
import json
import sys

from ..config import load_config
from ..env import detect_runtime, runtime_environment
from ..paths import config_path, runtime_paths
from .corpus import build_corpus


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", default="configs/experiment/tier1_build_smoke.yaml")
    args = parser.parse_args(argv)
    try:
        from ..kaggle.snapshot import code_version

        runtime = detect_runtime()
        paths = runtime_paths(runtime, runtime_environment(runtime))
        loaded = load_config(
            config_path("configs/base.yaml", paths.code),
            hardware=config_path("configs/hardware/mock.yaml", paths.code),
            model=config_path("configs/models/mock.yaml", paths.code),
            experiment=config_path(args.experiment, paths.code),
        )
        print(
            json.dumps(
                build_corpus(
                    loaded,
                    paths.artifact(f"builds/{loaded.config_hash}"),
                    git_sha=code_version(paths.code),
                ),
                indent=2,
            )
        )
        return 0
    except Exception:
        print("Generator smoke failed; inspect sanitized validation diagnostics.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
