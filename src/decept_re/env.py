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
