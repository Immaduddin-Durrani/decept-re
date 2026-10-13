"""Validate real candidate configuration identities before guest preparation."""
import json
from pathlib import Path
import re
import zipfile

import pytest

from decept_re.kaggle.local_linux import injected_counter_identity, local_plans, configuration_identity_for_amendment
from decept_re.kaggle.nim_matrix import Suite

ROOT = Path(__file__).resolve().parents[1]


def counter_factory(*args):
    return None


@pytest.mark.parametrize('name,expected', [
    ('nim_candidate_compatibility.json', 20),
    ('local_gpu_candidate_compatibility.json', 10)])
def test_real_candidate_plans_accept_pinned_injected_identity(name, expected):
    settings = json.loads((ROOT / 'configs' / name).read_bytes())
    registry = json.loads((ROOT / settings['model_registry']).read_bytes())
    identity = {'tokenizer_source': injected_counter_identity(counter_factory, registry)}
    old_invalid = {'tokenizer_source': 'injected-exact-counter'}
    amendment = {'original_identity': old_invalid, 'active_identity': identity, 'kind': 'source_fix'}
    identity = configuration_identity_for_amendment(identity, amendment)
    assert amendment['original_identity'] == old_invalid
    assert re.fullmatch('[0-9a-f]{64}', identity['tokenizer_source'])
    with zipfile.ZipFile(ROOT / 'notebooks/qwen14-portable-bundle.zip') as archive:
        baseline = json.loads(archive.read('baseline_config.json'))
    suite = Suite.model_validate(json.loads((ROOT / 'configs/nim_easy_positive.json').read_bytes()))
    plans = local_plans(settings, baseline, suite, registry, identity)[-1]
    assert len(plans) == expected
    for _, _, config, _ in plans:
        assert config.sandbox_identity['tokenizer_source'] == identity['tokenizer_source']


def test_counter_identity_tracks_registry_pins():
    first = injected_counter_identity(counter_factory, {'model': {'revision': 'first'}})
    assert first == injected_counter_identity(counter_factory, {'model': {'revision': 'first'}})
    assert first != injected_counter_identity(counter_factory, {'model': {'revision': 'changed'}})


def test_legacy_transport_amendment_preserves_valid_original_cells():
    original = {'transport': 'a' * 64}
    active = {'transport': 'b' * 64}
    assert configuration_identity_for_amendment(active, {
        'original_identity': original, 'active_identity': active}) == original
    with pytest.raises(ValueError, match='active source'):
        configuration_identity_for_amendment(original, {
            'original_identity': original, 'active_identity': active, 'kind': 'source_fix'})
