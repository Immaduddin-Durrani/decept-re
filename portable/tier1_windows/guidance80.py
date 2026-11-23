"""Frozen guidance-study preparation and explicit execution entry point."""

import argparse
import copy
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HOME = ROOT / "docs/team-progress/studies/runtime-guidance80-nemotron-v3"
MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
STUDY = "runtime-guidance80-nemotron-v3"


def load(path):
    return json.loads(Path(path).read_bytes())


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def frozen_digest(path):
    path = Path(path)
    data = path.read_bytes()
    if path.suffix in (".py", ".ps1", ".json", ".md", ".csv", ".txt"):
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def identity(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        allow_nan=False,
    ).encode()).hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="\n", dir=path.parent,
        delete=False, prefix=path.name + ".", suffix=".tmp",
    ) as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
        temporary = Path(stream.name)
    temporary.replace(path)


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def verify():
    freeze = load(HOME / "FREEZE.json")
    for name, expected in freeze["files"].items():
        path = (ROOT / name).resolve()
        allowed = [expected, *freeze.get("compatible_files", {}).get(name, [])]
        if not path.is_relative_to(ROOT) or frozen_digest(path) not in allowed:
            raise ValueError("Frozen study file differs: " + name)
    assignments = read_csv(HOME / "ASSIGNMENTS.csv")
    schedule = read_csv(HOME / "SCHEDULE.csv")
    if len(assignments) != 80 or len(schedule) != 80:
        raise ValueError("Expected 80 assignments and schedule rows")
    if {r["episode_id"] for r in assignments} != {r["episode_id"] for r in schedule}:
        raise ValueError("Schedule and allocation differ")
    return freeze, assignments, schedule


def resolve_inputs(mode="auto"):
    install = ROOT / "data/portable-windows/INSTALL.json"
    if mode == "auto":
        mode = "portable" if install.exists() else "original"
    if mode == "portable":
        settings = load(install)
        assets = Path(settings["assets"])
        config = load(assets / "CONFIGURATION.json")
        return mode, assets, config, load(assets / "MANIFEST_V2.json")
    freeze = ROOT / "data/tier1-freeze/emh30x1-v2"
    config = load(freeze / "CONFIGURATION.json")
    return mode, freeze, config, load(freeze / "MANIFEST_V2.json")


def scientific_settings(config):
    """Exclude host paths while retaining prompts and inference/VM settings."""
    model = next(m for m in config["model_profiles"] if m["model_id"] == MODEL)
    plan = copy.deepcopy(config["runtime_vm_plan"])
    for value in plan["environment"]["environment"]["guest_settings"].values():
        for name in ("qemu", "original_assets"):
            value.pop(name, None)
    for value in plan["tool_cap_amendment"]["guest_overlays"].values():
        value.pop("path", None)
    def host_independent(value):
        if isinstance(value, str):
            normalized = value.replace("\\", "/")
            if re.match(r"^[A-Za-z]:/", normalized):
                for marker in ("/scripts/", "/tools/", "/data/"):
                    if marker in normalized:
                        return "<host-root>" + normalized[normalized.index(marker):]
                return "<host-path>/" + normalized.rsplit("/", 1)[-1]
            return value
        if isinstance(value, list):
            return [host_independent(item) for item in value]
        if isinstance(value, dict):
            result = {host_independent(key): host_independent(item)
                      for key, item in value.items()}
            if len(result) != len(value):
                raise ValueError("Host-independent path keys collide")
            return result
        return value

    return host_independent({
        "parent_config_hash": config["config_hash"],
        "model_configuration": model["configuration_template"]["model"],
        "harness": model["configuration_template"]["harness"],
        "profile": model["profile"],
        "adapter_sha256": model["adapter_sha256"],
        "generation_tokens": model["generation_tokens"],
        "runtime_vm_plan": plan,
    })


def bind(worker, mode="auto"):
    freeze, assignments, schedule = verify()
    mode, assets, config, manifest = resolve_inputs(mode)
    if scientific_settings(config) != load(HOME / "PARENT_SETTINGS.json"):
        raise ValueError("Scientific settings differ from the frozen parent")
    parents = {r["episode_id"]: r for r in manifest}
    tasks = {r["study_episode_id"]: r for r in load(HOME / "RUNTIME_BINDINGS.json")}
    owned = {r["episode_id"]: r for r in assignments if r["worker"] == worker}
    selected = sorted(
        (r for r in schedule if r["worker"] == worker),
        key=lambda r: int(r["worker_sequence"]),
    )
    for row in selected:
        task = tasks[row["episode_id"]]
        parent = parents[owned[row["episode_id"]]["parent_tier1_episode_id"]]
        if parent != task["parent_cell"]:
            raise ValueError("Parent assignment differs: " + row["episode_id"])
    return {
        "worker": worker, "mode": mode, "assets": str(assets),
        "protocol_sha256": digest(HOME / "PROTOCOL.json"),
        "freeze_sha256": digest(HOME / "FREEZE.json"),
        "execution_source_sha256": {name: frozen_digest(ROOT / name)
                                     for name in freeze["files"]
                                     if not name.startswith("docs/")},
        "jobs": [dict(tasks[r["episode_id"]], schedule=r) for r in selected],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", choices=["worker-01", "worker-02", "worker-03"],
                        required=True)
    parser.add_argument("--mode", choices=["auto", "portable", "original"], default="auto")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--hours", type=float, default=24)
    parser.add_argument("--confirm")
    parser.add_argument("--primary-only", action="store_true",
                        help="Explicitly disable the backup credential in this process")
    args = parser.parse_args()
    binding = bind(args.worker, args.mode)
    binding["credential_policy"] = "primary-only" if args.primary_only else "configured"
    if not args.run:
        print(f"PASS offline: {args.worker}; {len(binding['jobs'])} assignments; "
              f"{binding['mode']} assets; prompts, schedule and bindings verified")
        return
    if not 4 <= args.hours <= 24:
        parser.error("Hours must be between 4 and 24")
    phrase = f"AUTHORIZE NEMOTRON80 {args.worker} {args.hours:.2f}H"
    if args.confirm != phrase:
        parser.error("Exact launch confirmation required: " + phrase)
    from portable.tier1_windows.guidance80_runtime import run
    run(binding, args.hours)


if __name__ == "__main__":
    main()
