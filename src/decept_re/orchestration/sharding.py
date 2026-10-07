"""Deterministic cost-balanced slices of a validated single-config manifest."""

import math

from ..schemas import ManifestRow


def shard_manifest(manifest: list[ManifestRow], count: int) -> list[list[ManifestRow]]:
    if type(count) is not int or count < 1:
        raise ValueError("Shard count must be a positive integer.")
    if len({r.episode_id for r in manifest}) != len(manifest):
        raise ValueError("Manifest contains duplicate episodes.")
    if len({r.config_hash for r in manifest}) > 1:
        raise ValueError("Shard one experiment configuration at a time.")
    if any(not math.isfinite(r.est_cost) or r.est_cost <= 0 for r in manifest):
        raise ValueError("Episode costs must be finite and positive.")
    shards = [[] for _ in range(count)]
    costs = [0.0] * count
    # Longest jobs first; stable manifest position breaks equal-cost ties.
    for position, row in sorted(enumerate(manifest), key=lambda item: (-item[1].est_cost, item[0])):
        target = min(range(count), key=lambda i: (costs[i], len(shards[i]), i))
        shards[target].append((position, row))
        costs[target] += row.est_cost
    return [[row for _, row in sorted(shard)] for shard in shards]


def select_shard(manifest: list[ManifestRow], index: int, count: int) -> list[ManifestRow]:
    """One-based i/n indexing, independent of account or machine identity."""
    if type(index) is not int or type(count) is not int or not 1 <= index <= count:
        raise ValueError("Shard index must be in 1..count.")
    return shard_manifest(manifest, count)[index - 1]


def main():
    import argparse
    import json

    from ..paths import config_path
    from .storage import atomic_bytes

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--shard", required=True, help="One-based i/n")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        index, count = (int(part) for part in args.shard.split("/"))
        rows = [
            ManifestRow.model_validate_json(line)
            for line in config_path(args.manifest).read_bytes().splitlines()
        ]
        selected = select_shard(rows, index, count)
        output = config_path(args.output)
        if output.exists():
            raise ValueError("Output already exists; choose a new shard artifact.")
        atomic_bytes(output, b"".join(r.model_dump_json().encode() + b"\n" for r in selected))
        print(
            json.dumps(
                {
                    "shard": args.shard,
                    "episodes": len(selected),
                    "estimated_episode_seconds": sum(r.est_cost for r in selected),
                }
            )
        )
    except (OSError, ValueError):
        parser.exit(1, "Sharding failed; check manifest, slice and output path.\n")


if __name__ == "__main__":
    main()
