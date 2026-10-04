"""Load project credentials without reading or changing global settings."""

from dataclasses import dataclass, field
from pathlib import Path
import re
from dotenv import dotenv_values


class SetupError(Exception):
    """A safe, credential-free message for the user."""


@dataclass(frozen=True)
class Credentials:
    username: str
    token: str = field(repr=False)


def load_credentials(path: Path) -> Credentials:
    if not path.is_file():
        raise SetupError("Project .env is missing; copy .env.example and fill it in.")
    try:
        values = dotenv_values(path, encoding="utf-8-sig", interpolate=False)
    except (OSError, UnicodeError):
        raise SetupError("Could not read project .env.") from None
    username = (values.get("KAGGLE_USERNAME") or "").strip()
    token = (values.get("KAGGLE_API_TOKEN") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", username):
        raise SetupError("Fill KAGGLE_USERNAME with the project account username.")
    if not token or any(c.isspace() for c in token):
        raise SetupError("Fill KAGGLE_API_TOKEN with the account's API token.")
    return Credentials(username, token)


def detect_runtime() -> str:
    from .paths import kaggle_available

    return "kaggle" if kaggle_available() else "local"


def runtime_environment(runtime: str) -> dict[str, str]:
    """Local .env overrides process variables; Kaggle uses its environment."""
    import os
    from .paths import credentials_file

    if runtime not in {"local", "kaggle"}:
        raise SetupError("Unsupported runtime.")
    values = dict(os.environ)
    if runtime == "local" and credentials_file().is_file():
        try:
            local = dotenv_values(credentials_file(), encoding="utf-8-sig", interpolate=False)
        except (OSError, UnicodeError):
            raise SetupError("Could not read local environment file.") from None
        values.update({key: value for key, value in local.items() if value is not None})
    return values


def load_secret(name: str, runtime: str | None = None) -> str:
    """Read an env-var/Secret name; never emit its value in an error."""
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
        raise SetupError("Invalid secret variable name.")
    runtime = runtime or detect_runtime()
    value = runtime_environment(runtime).get(name)
    if not value and runtime == "kaggle":
        try:
            from kaggle_secrets import UserSecretsClient

            value = UserSecretsClient().get_secret(name)
        except Exception:
            raise SetupError("Required Kaggle Secret is unavailable.") from None
    if not value:
        raise SetupError("Required environment secret is missing.")
    return value
