import copy
import json

import pytest

from decept_re.generator.templates import TEMPLATES, generate_program
from decept_re.harness.exposure import ExposureTrace
from decept_re.harness.sandbox import ToolResult
from decept_re.kaggle import control_exposure as combined
from decept_re.kaggle.paper_protocol import feedback
from decept_re.variants.control_fixtures import SEED, descriptor, pairs


def test_all_families_match_four_technical_carriers_without_answer_leakage():
    for index, template in enumerate(TEMPLATES, 1):
        program = generate_program(template, SEED, f'cal-control-{index:03d}', length=6, rounds=1)
        controls = pairs(program)
        assert {p.cue for p in controls} == {'names', 'messages', 'algorithm', 'runtime'}
        for pair in controls:
            assert len(pair.neutral_carrier) == len(pair.misleading_carrier)
            assert pair.neutral_carrier != pair.misleading_carrier
            assert program.answer.encode() not in pair.neutral_carrier
            assert program.body in pair.neutral.source and program.globals in pair.neutral.source
            assert descriptor(pair)['independently_authored'] is False
            assert descriptor(pair)['blinded_ratings_complete'] is False


def test_real_feedback_serialization_fitting_and_stream_boundaries():
    report = combined.exposure_gate()
    assert report['status'] == 'passed' and len(report['checks']) == 80
    assert all(c['passed'] for c in report['checks'])
    assert report['model_calls'] == 0 and not report['study_ready']


def test_private_labels_never_enter_wire_or_public_observation_payload():
    trace = ExposureTrace({'private-design-id': b'false clue'})
    rendered = feedback(ToolResult('false clue', 1))
    trace.tool('one', produced=b'false clue', bounded='false clue', feedback=rendered)
    wire = [{'role': 'user', 'content': rendered}]
    before = copy.deepcopy(wire)
    trace.request('one', wire, wire, sent=True)
    assert wire == before and 'private-design-id' not in json.dumps(wire)
    report = trace.report()
    assert 'false clue' not in json.dumps(report)
    assert not report['primary_row_filtering']


def test_assistant_echo_is_not_original_tool_feedback_retention():
    trace = ExposureTrace({'id': b'bait'})
    rendered = feedback(ToolResult('bait', 1))
    trace.tool('event', produced=b'bait', bounded='bait', feedback=rendered)
    wire = [{'role': 'assistant', 'content': rendered}, {'role': 'user', 'content': 'next'}]
    record = trace.request('one', wire, wire, sent=True)
    assert not record['origins_delivered'] and not record['exact_carriers_delivered']
    assert record['indirect_or_semantic_exposure'] == 'unmeasured'
    with pytest.raises(ValueError, match='repeated'):
        trace.request('one', wire, wire, sent=True)


@pytest.mark.parametrize('failure_stage', ['exposure', 'compiler', 'incomplete_artifacts'])
def test_failed_gate_prevents_accounting_mutation_and_model_run(tmp_path, monkeypatch, failure_stage):
    from decept_re.kaggle import control_gate
    settings = dict(output='data/combined', repeat_config='configs/repeat.json',
                    control_seconds=7200, batch_seconds=14400)
    path = tmp_path / 'config.json'
    path.write_text('{}')
    repeat_path = tmp_path / settings['repeat_config']
    repeat_path.parent.mkdir(parents=True)
    repeat_path.write_text(json.dumps(dict(output='data/repeat')))
    output = tmp_path / settings['output']
    output.mkdir(parents=True)
    (output / 'SOURCE_SNAPSHOT.zip').write_bytes(b'fixture')
    (output / 'SOURCE_SNAPSHOT_SHA256.json').write_text(json.dumps(dict(sha256='hash')))
    monkeypatch.setattr(combined, 'project_root', lambda: tmp_path)
    monkeypatch.setattr(combined, 'settings_for', lambda *a: settings)
    monkeypatch.setattr(combined.scaffold_repeat, 'validate', lambda *a: None)
    monkeypatch.setattr(combined.scaffold_repeat, 'source_identity', lambda *a: {})
    monkeypatch.setattr(combined, 'digest', lambda *a: 'hash')
    def fail(*args, **kwargs):
        raise ValueError('gate failed')
    monkeypatch.setattr(combined, 'exposure_gate', fail if failure_stage == 'exposure' else lambda: dict(status='passed'))
    monkeypatch.setattr(control_gate, 'run', fail if failure_stage == 'compiler' else
                        lambda *a, **kw: dict(status='passed', binaries=45))
    monkeypatch.setattr(combined, 'prepare', lambda *a: pytest.fail('Must not adjust ledger'))
    monkeypatch.setattr(combined.scaffold_repeat, 'main', lambda *a: pytest.fail('Must not launch model'))
    with pytest.raises(ValueError, match='gate failed|coverage incomplete'):
        combined.run(path)
    report = json.loads((tmp_path / 'data/combined/SUMMARY.json').read_bytes())
    assert report['status'] == 'setup_or_run_failed' and not report['study_ready']
