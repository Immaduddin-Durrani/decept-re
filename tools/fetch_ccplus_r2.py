"""Install the pinned public R2 archive, without touching any private controls."""
import argparse
import hashlib
import tarfile
import tempfile
import urllib.request
from pathlib import Path

NAME = "external120-offline-r2"
URL = f"https://github.com/Immaduddin-Durrani/decept-re/releases/download/{NAME}/{NAME}.tar.xz"
PIN = "c523ad43c3132f285693421793db8b941593f358963f14deed14296479b1fa4d"
ROOT = Path(__file__).resolve().parents[1] / "data/external-study-assets"


def install(root, archive=None):
    target = root / NAME
    if target.exists():
        raise FileExistsError(f"Preserving existing installation at {target}. Use the runner check.")
    if archive:
        data = archive.read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=90) as response:
            data = response.read(12_000_000)
    if hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError("Release SHA-256 mismatch")
    root.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix="r2-install-", dir=root))
    import io
    with tarfile.open(fileobj=io.BytesIO(data), mode="r|xz") as tar:
        for member in tar:
            dest = staging / member.name
            if not member.isfile() or not dest.resolve().is_relative_to(staging.resolve()):
                raise ValueError("Unexpected archive entry")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as source, dest.open("xb") as output:
                output.write(source.read())
            if dest.name == "program":
                dest.chmod(0o755)
    for line in (staging / "FILES.sha256").read_text().splitlines():
        expected, name = line.split("  ", 1)
        if hashlib.sha256((staging / name).read_bytes()).hexdigest() != expected:
            raise ValueError("Extracted file mismatch")
    staging.rename(target)
    print("Verified release at", target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Use a previously downloaded .tar.xz")
    install(ROOT, parser.parse_args().archive)
