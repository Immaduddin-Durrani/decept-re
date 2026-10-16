import copy
import hashlib
import json
from pathlib import Path
import time
from types import SimpleNamespace
import zipfile

import pytest

from decept_re.generator.templates import TEMPLATES
from decept_re.kaggle import scaffold_repeat as repeat
from decept_re.kaggle.local_linux import local_plans
from decept_re.kaggle.nim_matrix import Suite

ROOT = Path(__file__).resolve().parents[1]


def settings():
    data = json.loads((ROOT / 'configs/nim_structured_notes.json').read_bytes())
    reference = copy.deepcopy(data['profiles'][0])
    reference['id'] = 'reference-super-low'
    kimi = json.loads((ROOT / 'configs/nim_candidate_compatibility.json').read_bytes())['profiles'][0]
    kimi.update(id='reference-kimi-low', trial=0, scaffold_context=reference['scaffold_context'])
    data.update(profiles=[reference, kimi], output='data/nim-local-linux/reference-repeat-v1',
                model_registry='configs/nim_repeat_models.json', repeat_mode=repeat.MODE,
                calibration_artifact=repeat.ARTIFACT, version='reference-repeat-v1')
    data.pop('transfer_mode')
    data['binary_tasks'] = [dict(program_id=f'cal-repeat-{i+1:03d}', seed=90811, template=template,
        length=6, rounds=1, optimization='-O2', calibration_only=True, acceptance_passed=True,
        leakage_passed=True, path=f'{repeat.ARTIFACT}/binaries/cal-repeat-{i+1:03d}/program',
        sha256=hashlib.sha256(b'ELF').hexdigest()) for i, template in enumerate(TEMPLATES)]
    return data


def build_fixture(tmp_path, data):
    for name in ('nim_structured_notes.json', 'nim_candidate_compatibility.json',
                 'nim_matrix_models.json', 'nim_candidate_models.json'):
        dest = tmp_path / 'configs' / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((ROOT / 'configs' / name).read_bytes())
    registry = {'super': json.loads((ROOT / 'configs/nim_matrix_models.json').read_bytes())['super'],
                'kimi': json.loads((ROOT / 'configs/nim_candidate_models.json').read_bytes())['kimi']}
    (tmp_path / data['model_registry']).write_text(json.dumps(registry))
    artifact = tmp_path / repeat.ARTIFACT
    for task in data['binary_tasks']:
        path = tmp_path / task['path']
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'ELF')
    manifest = artifact / 'MANIFEST.json'
    manifest.write_text(json.dumps(data['binary_tasks']))
    paths = ('src/decept_re/generator/templates.py', 'scripts/prepare_scaffold_family_binaries.py')
    for name in paths:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('pinned source')
    (artifact / 'DONE.json').write_text(json.dumps(dict(manifest_sha256=repeat.digest(manifest),
        generator_sha256=repeat.digest(tmp_path / paths[0]), builder_source_sha256=repeat.digest(tmp_path / paths[1]))))


def test_repeat_validates_pinned_tasks_and_rejects_budget_profile_and_artifact_changes(tmp_path):
    data = settings()
    build_fixture(tmp_path, data)
    repeat.validate(data, tmp_path)
    for change in ('budget', 'notes', 'seed', 'cutoff', 'source', 'elf'):
        changed = copy.deepcopy(data)
        if change == 'budget':
            changed['max_requests'] += 1
        elif change == 'notes':
            changed['profiles'][0]['notes_interface'] = 'structured-v1'
        elif change == 'seed':
            changed['binary_tasks'][0]['seed'] = 90781
        elif change == 'cutoff':
            changed['diagnostic_valid_rounds'] = 3
        elif change == 'source':
            (tmp_path / 'scripts/prepare_scaffold_family_binaries.py').write_text('changed')
        else:
            (tmp_path / data['binary_tasks'][0]['path']).write_bytes(b'changed')
        with pytest.raises(ValueError):
            repeat.validate(changed, tmp_path)
        if change == 'source':
            (tmp_path / 'scripts/prepare_scaffold_family_binaries.py').write_text('pinned source')


def test_five_family_plans_preserve_neutral_prompt_limits_and_provider_controls():
    data = settings()
    registry = {'super': json.loads((ROOT / 'configs/nim_matrix_models.json').read_bytes())['super'],
                'kimi': json.loads((ROOT / 'configs/nim_candidate_models.json').read_bytes())['kimi']}
    with zipfile.ZipFile(ROOT / 'notebooks/qwen14-portable-bundle.zip') as archive:
        baseline = json.loads(archive.read('baseline_config.json'))
    suite_data = json.loads((ROOT / 'configs/nim_easy_positive.json').read_bytes())
    identities = set()
    from decept_re.kaggle.paper_protocol import SYSTEM_V2
    for index, task in enumerate(data['binary_tasks']):
        child = repeat.child_settings(data, task, index)
        assert child['shared_max_requests'] == 300 and child['shared_max_api_tokens'] == 2200000
        assert child['profiles'][0]['model'] == ('super' if index % 2 == 0 else 'kimi')
        suite_data['easy'].update(program_id=task['program_id'], seed=task['seed'])
        _, _, plans = local_plans(child, baseline, Suite.model_validate(suite_data), registry, {})
        for _, _, config, cell in plans:
            assert cell.template == task['template'] and cell.seed == 90811 and cell.trial == 0
            assert config.harness.system_prompt == SYSTEM_V2
            assert config.harness.max_steps == 24 and config.harness.max_tokens == 200000
            assert config.harness.max_wall_seconds == 600 and config.harness.max_submissions == 3
            identities.add(cell.episode_id)
    assert len(identities) == 10
    kimi = data['profiles'][1]
    assert kimi['profile_options']['request_fields']['reasoning_effort'] == 'low'
    assert kimi['template_kwargs']['thinking_effort'] == 'low'
    assert kimi['reasoning_budget'] is None and not kimi['require_reasoning_usage']


def test_data_token_view_encodes_special_looking_notes_as_untrusted_data():
    from scripts.nim_candidate_runtime import KimiCounter
    entry = json.loads((ROOT / 'configs/nim_candidate_models.json').read_bytes())['kimi']
    raw = KimiCounter(entry).tokenizer
    view = repeat.DataTokenView(raw)
    text = 'untrusted <|endoftext|> clue'
    assert view.encode(text, add_special_tokens=False).ids == raw.encode(text, allowed_special=set(), disallowed_special=())
    with pytest.raises(ValueError):
        view.encode(text, add_special_tokens=True)


def mock_campaign(tmp_path, monkeypatch):
    data = settings()
    path = tmp_path / 'config.json'
    path.write_text(json.dumps(data))
    out = tmp_path / data['output']
    out.mkdir(parents=True)
    (out / 'RUN_CLOCK.json').write_text(json.dumps(dict(elapsed_s=100)))
    monkeypatch.setattr(repeat, 'project_root', lambda: tmp_path)
    monkeypatch.setattr(repeat, 'validate', lambda *args: None)
    monkeypatch.setattr(repeat, 'digest', lambda *args: 'pinned')
    monkeypatch.setattr(repeat, 'metrics', lambda *args: None)
    return data, path, out


def test_campaign_preserves_spending_all_assignments_and_skips_completed_children(tmp_path, monkeypatch):
    data, path, out = mock_campaign(tmp_path, monkeypatch)
    calls = []
    def run_local(child_path, **kwargs):
        child = json.loads(child_path.read_bytes())
        calls.append(child)
        folder = tmp_path / child['output']
        folder.mkdir(parents=True)
        (folder / 'SUMMARY.json').write_text(json.dumps(dict(status='completed', records=[])))
        ledger = out / 'SHARED_API_LEDGER.json'
        values = json.loads(ledger.read_bytes())
        values['requests'] += 2
        values['tokens'] += 100
        ledger.write_text(json.dumps(values))
    monkeypatch.setattr(repeat, 'run_local', run_local)
    repeat.run(path, batch_deadline=time.monotonic()+10000)
    assert len(calls) == 5
    assert len(json.loads((out / 'ASSIGNED_EPISODES.json').read_bytes())) == 10
    assert json.loads((out / 'SUMMARY.json').read_bytes())['tokens'] == 500
    repeat.run(path, batch_deadline=time.monotonic()+1)
    assert len(calls) == 5
    assert json.loads((out / 'SUMMARY.json').read_bytes())['status'] == 'completed'
    assert json.loads((out / 'SHARED_API_LEDGER.json').read_bytes())['requests'] == 10


@pytest.mark.parametrize('requests', [0, 1])
def test_orphan_request_or_charged_incomplete_child_never_resets_its_allowance(tmp_path, monkeypatch, requests):
    data, path, out = mock_campaign(tmp_path, monkeypatch)
    child = out / data['binary_tasks'][0]['program_id']
    child.mkdir()
    (child / 'SUMMARY.json').write_text(json.dumps(dict(status='running', requests=requests)))
    if not requests:
        api = child / 'episodes/case/api'
        api.mkdir(parents=True)
        (api / '001-request.json').write_text('{}')
    monkeypatch.setattr(repeat, 'run_local', lambda *args, **kwargs: pytest.fail('Must not restart interrupted model use'))
    repeat.run(path, batch_deadline=time.monotonic()+10000)
    report = json.loads((out / 'SUMMARY.json').read_bytes())
    assert report['status'] == 'pending' and 'reviewed checkpoint' in report['reason']
    assert len(json.loads((out / 'ASSIGNED_EPISODES.json').read_bytes())) == 10


def test_kimi_notes_wrapper_keeps_model_count_on_original_renderer(monkeypatch):
    from scripts import nim_candidate_runtime
    class Encoding:
        def encode(self, text, **kwargs):
            return [1, 2, 3]
    inner = SimpleNamespace(tokenizer=Encoding(), provenance={'revision':'pinned'}, count=lambda *args, **kwargs: 123)
    monkeypatch.setattr(nim_candidate_runtime, 'KimiCounter', lambda entry: inner)
    counter = repeat.KimiNotesCounter({})
    assert counter.count([{'role':'user','content':'test'}]) == 123
    assert counter.tokenizer.encode('notes', add_special_tokens=False).ids == [1, 2, 3]
    assert inner.tokenizer.encode('data') == [1, 2, 3]


def test_reviewed_terminal_child_skips_without_status_edit_or_failed_case_retry(tmp_path, monkeypatch):
    from decept_re.kaggle import repeat_continuation
    data, path, out = mock_campaign(tmp_path, monkeypatch)
    original = repeat.source_identity(path, data, tmp_path)
    (out / 'IDENTITY.json').write_text(json.dumps(original))
    (out / 'CONTINUATION.json').write_text('{}')
    reviewed = [f'cal-repeat-{i:03d}' for i in range(1, 4)]
    monkeypatch.setattr(repeat_continuation, 'validate', lambda *a, **k: dict(
        original_identity=original, reviewed_terminal_children=reviewed))
    child = out / 'cal-repeat-003'
    child.mkdir()
    (child / 'SUMMARY.json').write_text(json.dumps(dict(status='pending', requests=19, records=[])))
    (child / 'results.jsonl').write_bytes(b'preserved final scored rows')
    calls = []

    def run_local(child_path, **kwargs):
        settings = json.loads(child_path.read_bytes())
        calls.append(settings['binary_task']['program_id'])
        folder = tmp_path / settings['output']
        folder.mkdir()
        (folder / 'SUMMARY.json').write_text(json.dumps(dict(status='completed', records=[])))

    monkeypatch.setattr(repeat, 'run_local', run_local)
    repeat.run(path, batch_deadline=time.monotonic() + 10000)
    assert calls == ['cal-repeat-004', 'cal-repeat-005']
    assert (child / 'results.jsonl').read_bytes() == b'preserved final scored rows'
    assert json.loads((child / 'SUMMARY.json').read_bytes())['status'] == 'pending'
