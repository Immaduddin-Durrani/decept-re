# ruff: noqa: E402
# Fresh session supported. Internet ON, accelerator T4 x2.
REMAINING_GPU_HOURS = None  # Enter the CURRENT remaining GPU quota.
APPROVE_90_MINUTES = False  # Set True when ready.
RESET_AND_TEAM_NOTE = "Unknown; I authorize this bounded calibration run."

import base64
import hashlib
import io
import json
import traceback
import zipfile
from pathlib import Path

if (
    type(REMAINING_GPU_HOURS) not in (int, float)
    or not 2.5 <= REMAINING_GPU_HOURS <= 30
    or APPROVE_90_MINUTES is not True
):
    raise ValueError("Enter fresh GPU hours (at least 2.5) and set approval True.")

BUNDLE_SHA = "d9b38c46941f633ad76fc0cbf9196645d08679d9ae59d48b8e1b99594e2a3edd"
MANIFEST_SHA = "56bc31f946ebbd8933ed3bcc3c6fe3575b7d7eccda60c074439a2759cddd5236"
root = Path("/kaggle/working/qwen14-portable-code")
root.mkdir(parents=True, exist_ok=True)

# The downloadable notebook embeds this bundle. A pasted cell reads Kaggle Input.
encoded = globals().get("PORTABLE_BUNDLE_B64")
blob = base64.b64decode(encoded, validate=True) if encoded else None
if blob is None:
    candidates = list(Path("/kaggle/input").rglob("qwen14-portable-bundle.zip"))
    candidates += [Path("/kaggle/working/qwen14-portable-bundle.zip")]
    for candidate in candidates:
        if candidate.is_file() and candidate.stat().st_size < 1_000_000:
            content = candidate.read_bytes()
            if hashlib.sha256(content).hexdigest() == BUNDLE_SHA:
                blob = content
                break

if blob is not None:
    if hashlib.sha256(blob).hexdigest() != BUNDLE_SHA:
        raise RuntimeError("Portable bundle checksum mismatch.")
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        for name in archive.namelist():
            if "/" in name or "\\" in name or ":" in name or name in (".", ".."):
                raise RuntimeError("Unsafe bundle entry.")
            (root / name).write_bytes(archive.read(name))
else:
    # Kaggle may automatically unpack an uploaded ZIP into its dataset folder.
    for manifest in Path("/kaggle/input").rglob("BUNDLE_CHECKSUMS.json"):
        if (
            manifest.stat().st_size < 10_000
            and hashlib.sha256(manifest.read_bytes()).hexdigest() == MANIFEST_SHA
        ):
            root = manifest.parent
            break

manifest = root / "BUNDLE_CHECKSUMS.json"
if not manifest.is_file() or hashlib.sha256(manifest.read_bytes()).hexdigest() != MANIFEST_SHA:
    raise RuntimeError(
        "Attach the small qwen14-portable-bundle ZIP as a private Kaggle input, or use the supplied one-cell notebook."
    )
checks = json.loads(manifest.read_bytes())
for name, expected in checks.items():
    path = root / name
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise RuntimeError(f"Bundle member failed verification: {name}")
print(
    "Pinned source/config restored; notebook history and old outputs are not required.", flush=True
)


def package_outputs(out):
    out = Path(out)
    target = out / "pilot-results.zip"
    # Keep reports/transcripts; exclude weights, private oracle files and dependencies.
    excluded = {"corpus", "recovery", "dependencies", "recreated-baseline-corpus"}
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(out.rglob("*")):
            relative = path.relative_to(out)
            if (
                path.is_file()
                and not path.is_symlink()
                and path != target
                and not excluded.intersection(relative.parts)
            ):
                archive.write(path, relative.as_posix())
    print(f"Download: {target}", flush=True)


runner = (root / "runner.py").read_text(encoding="utf-8")
history = globals().get("In", [])
launcher_text = history[-1] if history else ""
if not launcher_text:
    raise RuntimeError("Run this as a normal notebook cell so its source can be recorded.")
namespace = {
    "__name__": "__main__",
    "REMAINING_GPU_HOURS": REMAINING_GPU_HOURS,
    "APPROVE_90_MINUTES": APPROVE_90_MINUTES,
    "RESET_AND_TEAM_NOTE": RESET_AND_TEAM_NOTE,
    "BUNDLE_ROOT": str(root),
    "BUNDLE_SHA256": BUNDLE_SHA,
    "RUNNER_TEXT": runner,
    "LAUNCHER_TEXT": launcher_text,
    "PACKAGE_OUTPUTS": package_outputs,
}
try:
    exec(compile(runner, str(root / "runner.py"), "exec"), namespace)
except BaseException as exc:
    out = namespace.get("OUT")
    if out is not None and Path(out).is_dir():
        (Path(out) / "EARLY_FAILURE.json").write_text(
            json.dumps(
                {
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    raise
finally:
    out = namespace.get("OUT")
    if out is not None and Path(out).is_dir():
        package_outputs(out)
