"""Missing/private dataset semantics and duplicate-creation protection."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from requests import Response
from requests.exceptions import HTTPError


def publisher(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts/publish_nim_rich_assets.py"
    spec = importlib.util.spec_from_file_location("rich_publisher", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "STAGING", tmp_path)
    return module


def denied():
    response = Response()
    response.status_code = 403
    raise HTTPError(response=response)


def test_absent_dataset_creates_without_initial_status_probe(tmp_path, monkeypatch):
    module = publisher(tmp_path, monkeypatch)
    calls = []
    api = SimpleNamespace(
        dataset_list=lambda **k: [],
        dataset_create_new=lambda *a, **k: calls.append("create"),
        dataset_status=lambda ref: "ready",
    )
    assert module.ensure_dataset(api, tmp_path, "owner/new") == "ready"
    assert calls == ["create"]
    assert (
        json.loads((tmp_path / "DATASET_CREATION.json").read_bytes())["status"]
        == "creation_accepted"
    )


def test_existing_private_403_is_not_treated_as_absent(tmp_path, monkeypatch):
    module = publisher(tmp_path, monkeypatch)
    api = SimpleNamespace(
        dataset_list=lambda **k: [SimpleNamespace(ref="owner/existing")],
        dataset_status=lambda ref: denied(),
        dataset_create_new=lambda *a, **k: pytest.fail(
            "Must not recreate existing private dataset"
        ),
    )
    with pytest.raises(HTTPError):
        module.ensure_dataset(api, tmp_path, "owner/existing")


def test_creation_receipt_prevents_duplicate_after_pending_403(tmp_path, monkeypatch):
    module = publisher(tmp_path, monkeypatch)
    (tmp_path / "DATASET_CREATION.json").write_text(
        json.dumps({"dataset": "owner/new", "status": "creation_requested"})
    )
    api = SimpleNamespace(
        dataset_list=lambda **k: [],
        dataset_status=lambda ref: denied(),
        dataset_create_new=lambda *a, **k: pytest.fail("Must not duplicate uncertain creation"),
    )
    assert module.ensure_dataset(api, tmp_path, "owner/new") == "processing"


def test_owned_inventory_paginates_and_fails_closed(tmp_path, monkeypatch):
    module = publisher(tmp_path, monkeypatch)
    api = SimpleNamespace(
        dataset_list=lambda **k: (
            [SimpleNamespace(ref="owner/new")]
            if k["page"] == 2
            else [SimpleNamespace(ref="owner/old")]
        )
    )
    assert module.owned_dataset_exists(api, "owner/new")
    api.dataset_list = lambda **k: None
    with pytest.raises(RuntimeError, match="unavailable"):
        module.owned_dataset_exists(api, "owner/new")


@pytest.mark.parametrize("length,valid", [(6, True), (50, True), (51, False), (55, False)])
def test_metadata_title_limits_before_network_calls(tmp_path, monkeypatch, length, valid):
    module = publisher(tmp_path, monkeypatch)
    metadata = {"id": "owner/new-dataset", "title": "x" * length, "licenses": [{"name": "other"}]}
    if valid:
        module.validate_metadata(metadata)
    else:
        (tmp_path / "dataset-metadata.json").write_text(json.dumps(metadata))
        api = SimpleNamespace(
            dataset_list=lambda **k: pytest.fail("No API calls for invalid metadata")
        )
        with pytest.raises(ValueError, match="title"):
            module.ensure_dataset(api, tmp_path, "owner/new-dataset")
        assert not (tmp_path / "DATASET_CREATION.json").exists()
