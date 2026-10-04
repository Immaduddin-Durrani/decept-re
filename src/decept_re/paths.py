"""Centralized filesystem locations for the project launcher."""
from pathlib import Path


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def credentials_file() -> Path:
    return project_root() / ".env"
