# Run once before the main cell to restore Kaggle's unpacked bundle.
import base64
import hashlib
import io
import json
import zipfile
from pathlib import Path

INPUT = Path("/kaggle/input/datasets/zalzalakhan/qwen14-portable-bundle")
SOURCE_SHA = "4c2fc2cffbd74bd9c7736302c7a17a1ccb9662b68211d0b1adc30586b6307e9b"
BUNDLE_SHA = "d9b38c46941f633ad76fc0cbf9196645d08679d9ae59d48b8e1b99594e2a3edd"

if not INPUT.is_dir():
    raise RuntimeError(
        "Dataset is visible in the sidebar but absent from this running filesystem. "
        "Stop and start the Kaggle session, then rerun this preparation cell."
    )


def make_zip(files, date):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in files:
            info = zipfile.ZipInfo(name, date)
            info.create_system = 0
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, content)
    return buffer.getvalue()


source_zip = INPUT / "source_snapshot.zip"
if source_zip.is_file():
    source_bytes = source_zip.read_bytes()
else:
    source = INPUT / "source_snapshot"
    checks = json.loads((source / "CODE_CHECKSUMS.json").read_bytes())
    files = []
    for name in [*sorted(checks), "VERSION", "CODE_CHECKSUMS.json"]:
        path = source / name
        if not path.resolve().is_relative_to(source.resolve()):
            raise RuntimeError("Unsafe source path.")
        files.append((name, path.read_bytes()))
    source_bytes = make_zip(files, (1980, 1, 1, 0, 0, 0))

if hashlib.sha256(source_bytes).hexdigest() != SOURCE_SHA:
    raise RuntimeError("Restored source differs from its original checksum; stopped.")

names = [
    "BUNDLE_CHECKSUMS.json",
    "baseline_checksums.json",
    "baseline_config.json",
    "baseline_manifest.jsonl",
    "runner.py",
    "source_snapshot.zip",
]
files = [
    (name, source_bytes if name == "source_snapshot.zip" else (INPUT / name).read_bytes())
    for name in sorted(names)
]
bundle_bytes = make_zip(files, (2026, 10, 9, 0, 0, 0))

if hashlib.sha256(bundle_bytes).hexdigest() != BUNDLE_SHA:
    raise RuntimeError("Restored bundle differs from its original checksum; stopped.")

output = Path("/kaggle/working/qwen14-portable-bundle.zip")
output.parent.mkdir(parents=True, exist_ok=True)
output.write_bytes(bundle_bytes)
PORTABLE_BUNDLE_B64 = base64.b64encode(bundle_bytes).decode()
print("Original source and bundle checksums verified.")
print("Restored:", output)
print("Now rerun the main 14B cell unchanged in this same session.")
