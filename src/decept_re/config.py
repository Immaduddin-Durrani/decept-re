"""Layered YAML loading, strict validation and experiment identity hashing."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Any

from pydantic import ValidationError
import yaml

from .schemas import ProjectConfig, canonical_json


class ConfigurationError(ValueError):
    """Safe configuration diagnostics which never include input values."""


class UniqueLoader(yaml.SafeLoader):
    pass


def unique_mapping(loader, node, deep=False):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if not isinstance(key, str) or key in result:
            raise ConfigurationError("YAML mapping keys must be strings and unique.")
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)


def read_yaml(path: Path) -> dict[str, Any]:
    try:
        with path.open(encoding="utf-8-sig") as stream:
            value = yaml.load(stream, Loader=UniqueLoader)
    except (OSError, UnicodeError, yaml.YAMLError):
        raise ConfigurationError(
            "Cannot read a configuration layer; check the file and YAML syntax."
        ) from None
    if not isinstance(value, dict):
        raise ConfigurationError("Each configuration layer must be a YAML mapping.")
    reject_secret_values(value)
    return value


def reject_secret_values(value: Any, ancestors: set[int] | None = None) -> None:
    """Reject credentials and cyclic YAML before overlaying any layer."""
    forbidden = {
        "api_key",
        "token",
        "access_token",
        "password",
        "secret",
        "kaggle_key",
        "kaggle_api_token",
    }
    ancestors = set() if ancestors is None else ancestors
    if isinstance(value, (dict, list)):
        if id(value) in ancestors:
            raise ConfigurationError("Cyclic YAML aliases are not supported.")
        ancestors.add(id(value))
        if isinstance(value, dict):
            for key, child in value.items():
                if not isinstance(key, str) or key.lower() in forbidden:
                    raise ConfigurationError(
                        "Configuration cannot contain credentials; use env-var names."
                    )
                reject_secret_values(child, ancestors)
        else:
            for child in value:
                reject_secret_values(child, ancestors)
        ancestors.remove(id(value))
    elif isinstance(value, str):
        # Common provider key prefixes must never be embedded in configuration.
        import re

        if re.search(r"(?:KGAT_|nvapi-|sk-)[A-Za-z0-9_-]{12,}", value):
            raise ConfigurationError(
                "Configuration contains a credential-like value; use env-var names."
            )


def deep_merge(base: dict, overlay: dict) -> dict:
    result = deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


def cli_overrides(items: list[str]) -> dict:
    result = {}
    for item in items:
        if "=" not in item:
            raise ConfigurationError("Overrides use section.field=value.")
        key, text = item.split("=", 1)
        parts = key.split(".")
        if not all(part.isidentifier() for part in parts):
            raise ConfigurationError("Invalid override field path.")
        try:
            value = yaml.load(text, Loader=UniqueLoader)
        except yaml.YAMLError:
            raise ConfigurationError("Override value is not valid YAML.") from None
        current = result
        for part in parts[:-1]:
            if part in current and not isinstance(current[part], dict):
                raise ConfigurationError("Conflicting override paths.")
            current = current.setdefault(part, {})
        if parts[-1] in current:
            raise ConfigurationError("Duplicate override field.")
        current[parts[-1]] = value
    reject_secret_values(result)
    return result


def hash_payload(config: ProjectConfig) -> dict:
    payload = config.model_dump(mode="json")
    # These are operational settings; results carry the complete run_control.
    for key in ("labels", "notes", "quota", "frozen"):
        payload.pop(key)
    payload.pop("run")
    if not payload["sandbox_identity"]:
        payload.pop("sandbox_identity")
    payload["model"].pop("date_probed")
    payload["model"].pop("known_quirks")
    payload["model"].pop("probe_passed")
    return payload


def config_hash(config: ProjectConfig) -> str:
    return hashlib.sha256(canonical_json(hash_payload(config))).hexdigest()


@dataclass(frozen=True)
class LoadedConfig:
    config: ProjectConfig
    layers: tuple[str, ...]

    @property
    def config_hash(self) -> str:
        return config_hash(self.config)


def load_config(
    base: Path,
    *,
    hardware: Path | None = None,
    model: Path | None = None,
    experiment: Path | None = None,
    overrides: list[str] | None = None,
) -> LoadedConfig:
    merged: dict = {}
    layers = []
    for path in (base, hardware, model, experiment):
        if path is not None:
            merged = deep_merge(merged, read_yaml(path))
            layers.append(str(path))
    merged = deep_merge(merged, cli_overrides(overrides or []))
    try:
        validated = ProjectConfig.model_validate(merged)
    except ValidationError as error:
        codes = sorted(
            {issue["type"] for issue in error.errors(include_input=False, include_context=False)}
        )
        raise ConfigurationError(
            "Configuration rejected ("
            + ", ".join(codes)
            + "); check schema fields and constraints."
        ) from None
    return LoadedConfig(validated, tuple(layers))
