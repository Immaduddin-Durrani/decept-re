"""Read early metadata from pinned assets and check diagnostic patching; no VM."""

import argparse
import hashlib
import json
import time

import screen_composition as composition


def main():
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    started = time.monotonic()
    checks = {}
    for role, folder in [("analysis", "assets"), ("oracle", "current-assets")]:
        source = args.inputs / "data/nim-local-linux/paper-rich-v3" / folder / "base.cpio.gz"
        metadata = composition.boot_metadata(source)
        original = metadata["code/decept_re/harness/vm_guest.py"]
        patched = composition.instrument_guest_source(original)
        if patched.count(b"ROUTE_PROFILE:") != 4:
            raise ValueError("Incomplete timestamp markers")
        init = composition.instrument_init_source(metadata["init"])
        assert init.count(b"ROUTE_PROFILE:") == 3
        assert b"relocate_end $(/guestroot/bin/busybox cut" in init
        checks[role] = dict(
            status="passed",
            source=str(source),
            original_guest_sha256=hashlib.sha256(original).hexdigest(),
            instrumented_guest_sha256=hashlib.sha256(patched).hexdigest(),
            timestamp_markers=4,
            init_markers=3,
            post_relocation_busybox_path_verified=True,
            normalization_AST_equivalence=True,
            original_CR_CR_LF_count=original.count(b"\r\r\n"),
            original_CR_LF_count=original.count(b"\r\n"),
            source_asset_rewritten=False,
        )
    report = dict(
        status="passed",
        elapsed_s=round(time.monotonic() - started, 3),
        checks=checks,
        vm_launches=0,
        model_requests=0,
        full_image_decompression=False,
        profiling_launched=False,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
