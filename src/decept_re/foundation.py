"""Cheap A1 validation CLI. It does not launch episodes or contact providers."""

import argparse
import importlib.metadata
import json
import sys
from pydantic import ValidationError
from .config import ConfigurationError, load_config
from .env import SetupError, detect_runtime, runtime_environment
from .paths import config_path, runtime_paths
from .schemas import SCHEMA_VERSION


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="configs/base.yaml")
    parser.add_argument("--hardware", default="configs/hardware/mock.yaml")
    parser.add_argument("--model", default="configs/models/mock.yaml")
    parser.add_argument("--experiment", default="configs/experiment/foundation_mock.yaml")
    parser.add_argument("--set", action="append", default=[], dest="overrides")
    args = parser.parse_args(argv)
    try:
        runtime = detect_runtime()
        paths = runtime_paths(runtime, runtime_environment(runtime))
        loaded = load_config(
            config_path(args.base, paths.code),
            hardware=config_path(args.hardware, paths.code),
            model=config_path(args.model, paths.code),
            experiment=config_path(args.experiment, paths.code),
            overrides=args.overrides,
        )
        print(
            json.dumps(
                {
                    "schema_version": SCHEMA_VERSION,
                    "config_hash": loaded.config_hash,
                    "config_version": loaded.config.config_version,
                    "model_id": loaded.config.model.model_id,
                    "runtime": runtime,
                    "frozen": loaded.config.frozen,
                    "paths": {
                        "code": str(paths.code),
                        "inputs": str(paths.inputs),
                        "outputs": str(paths.outputs),
                    },
                    "python": sys.version.split()[0],
                    "pydantic": importlib.metadata.version("pydantic"),
                },
                indent=2,
            )
        )
        return 0
    except (ConfigurationError, SetupError, ValueError, ValidationError):
        print(
            "Foundation validation failed; check configuration files and schema constraints.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
