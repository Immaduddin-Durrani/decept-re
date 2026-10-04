"""The only module which resolves filesystem paths."""

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import tempfile
from typing import Mapping


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def credentials_file() -> Path:
    return project_root() / ".env"


def bootstrap_locations(script: str):
    """Standalone Kaggle startup paths; copied unchanged into the code dataset."""
    dataset = Path(script).resolve().parent
    working = Path("/kaggle/working")
    return dataset, working / "repo", Path(tempfile.gettempdir()) / "decept-re-env", working / "out"


def cpu_bootstrap_script(slug: str):
    validate_artifact_path(slug)
    return str(PurePosixPath("/kaggle/input") / slug / "bootstrap.py")


def find_cpu_bootstrap(input_root, expected_sha):
    """Find one verified snapshot despite differing Kaggle mount layouts."""
    matches = {
        p.resolve()
        for p in Path(input_root).rglob("bootstrap.py")
        if (p.parent / "VERSION").is_file()
        and (p.parent / "VERSION").read_text().strip() == expected_sha
    }
    if len(matches) != 1:
        raise ValueError(f"Expected one code snapshot bootstrap; found {len(matches)}.")
    return next(iter(matches))


def kaggle_available() -> bool:
    return Path("/kaggle/working").is_dir()


def validate_artifact_path(relative: str) -> str:
    if (
        not relative
        or relative.startswith("/")
        or "\\" in relative
        or ":" in relative
        or any(part in {"", ".", ".."} for part in relative.split("/"))
    ):
        raise ValueError("Artifact paths must be canonical relative portable paths.")
    return relative


def resolve_inside(root: Path, relative: str) -> Path:
    validate_artifact_path(relative)
    candidate = Path(relative)
    resolved_root = root.resolve()
    resolved = (resolved_root / candidate).resolve()
    if not resolved.is_relative_to(resolved_root):
        raise ValueError("Artifact path escapes its root.")
    return resolved


def config_path(value: str, code_root: Path | None = None) -> Path:
    path = Path(value).expanduser()
    return (
        ((code_root or project_root()) / path).resolve()
        if not path.is_absolute()
        else path.resolve()
    )


@dataclass(frozen=True)
class RuntimePaths:
    code: Path
    inputs: Path
    outputs: Path

    def artifact(self, relative: str) -> Path:
        return resolve_inside(self.outputs, relative)


def runtime_paths(runtime: str, variables: Mapping[str, str]) -> RuntimePaths:
    if runtime not in {"local", "kaggle"}:
        raise ValueError("Unsupported runtime.")
    defaults = (
        (project_root(), project_root() / "data", project_root() / "data" / "out")
        if runtime == "local"
        else (project_root(), Path("/kaggle/input"), Path("/kaggle/working/out"))
    )
    values = []
    for key, fallback in zip(
        ("DECEPT_RE_CODE_ROOT", "DECEPT_RE_INPUT_ROOT", "DECEPT_RE_OUTPUT_ROOT"), defaults
    ):
        path = Path(variables.get(key) or fallback).expanduser()
        values.append(
            (project_root() / path).resolve() if not path.is_absolute() else path.resolve()
        )
    return RuntimePaths(*values)
