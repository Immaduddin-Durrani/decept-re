import base64
import copy
import hashlib
import json
from pathlib import Path
import sys

import pytest

import pilot_build as build
import pilot_report as report
import pilot_run as run

ORCA = Path('D:/Orca/home/workspaces/Project/Comsec-Project')
KEY = dict(answer='abcDEF123', solver_answer='zzzDEF123', traps=dict(names='n1', messages='m1', algorithm='6a09e667', runtime='r1'))


def test_acceptance_inputs_separate_good_from_wrong():
    xs, good = build.acceptance_inputs(KEY, 290001)
    assert good == 2 and xs[:2] == ['abcDEF123', 'zzzDEF123']
    assert len(xs) == len(set(xs[:2])) + len(xs[2:]) and not set(xs[:2]) & set(xs[2:])
    assert xs == build.acceptance_inputs(KEY, 290001)[0]          # seeded, reproducible
    solo, good1 = build.acceptance_inputs(dict(KEY, solver_answer=None), 5)
    assert good1 == 1 and 'zzzDEF123' not in solo[:1]


def test_verify_code_pins_exact_exit_codes():
    code = build.verify_code(['a', 'b', 'c'], 1)
    assert '[0]*1+[1]*(len(xs)-1)' in code and 'not r.stdout and not r.stderr' in code
    assert json.loads(base64.b64decode(code.split("b64decode('")[1].split("')")[0])) == ['a', 'b', 'c']


def test_source_commands_chunk_and_reassemble():
    source = 'int main(void){return 0;}\n' * 400
    commands = build.source_commands(source, chunk=700)
    assert len(commands) > 1 and "'wb'" in commands[0] and all("'ab'" in c for c in commands[1:])
    assert max(len(c) for c in commands) < 1000                       # every guest command stays short
    pieces = [c.split("b64decode('")[1].split("')")[0] for c in commands]
    assert base64.b64decode(''.join(pieces)).decode() == source


def test_plan_ids_are_neutral_and_disjoint_from_real_evaluation():
    from importlib import import_module
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
    specs = import_module('decept_re.generator.pilot_set').CAPABILITY_BATCH
    assert len({s.program_id for s in specs}) == 10
    assert all(s.program_id.startswith('eval-pilot-') and 290001 <= s.seed <= 290010 for s in specs)
    assert not any(t in s.program_id for s in specs for t in ('very', 'easy', 'hard', 'medium', 'cap', 've', 'vh'))
    assert not {s.seed for s in specs} & set(range(210001, 210400))
    tiers = [s.tier for s in sorted(specs, key=lambda s: s.program_id)]
    assert tiers != sorted(tiers, key=('very_easy', 'easy', 'medium', 'hard', 'very_hard').index)   # id order does not leak tier
    assert {t: tiers.count(t) for t in set(tiers)} == {t: 2 for t in set(tiers)}


def fake_configuration():
    parent = dict(config_hash='a' * 64, model_profiles=[dict(model_id='nvidia/m1'), dict(model_id='z-ai/m2'), dict(model_id='stepfun-ai/m3')],
                  assets_root='old', private_controls_path='old', programs=[], frozen=True, tier1_authorized=False)
    plan = dict(programs=[dict(program_id=f'eval-pilot-{i:02d}', seed=290000 + i, template='chained_state' if i % 2 else 'table_transform',
                               tier='easy') for i in range(1, 11)])
    return parent, plan


def test_pilot_configuration_has_its_own_identity_and_leaves_parent_alone():
    parent, plan = fake_configuration()
    snapshot = json.dumps(parent, sort_keys=True)
    cfg = run.pilot_configuration(parent, plan)
    assert json.dumps(parent, sort_keys=True) == snapshot
    assert cfg['config_hash'] != parent['config_hash'] and cfg['parent_config_hash'] == parent['config_hash']
    assert cfg['pilot'] is True and cfg['frozen'] is False and cfg['tier1_authorized'] is False
    assert cfg['assets_root'].replace('\\', '/').endswith('capability-v1/assets') and len(cfg['programs']) == 10
    again = run.pilot_configuration(parent, plan)
    assert again['config_hash'] == cfg['config_hash']                 # deterministic


def test_cell_rows_cover_program_by_model_and_label_placeholders():
    parent, plan = fake_configuration()
    cfg = run.pilot_configuration(parent, plan)
    records = [dict(program_id=p['program_id'], variant='B0', binary_sha256=hashlib.sha256(p['program_id'].encode()).hexdigest(),
                    binary_path=f"binaries/{p['program_id']}/B0/program") for p in plan['programs']]
    rows = run.cell_rows(cfg, plan, records, lambda *a: hashlib.sha1('|'.join(map(str, a)).encode()).hexdigest()[:16])
    assert len(rows) == 30 and len({r['episode_id'] for r in rows}) == 30
    assert all(r['split'] == 'evaluation' and r['variant'] == 'B0' and r['cue'] == 'baseline' and r['trial'] == 0 for r in rows)
    assert {r['template'] for r in rows} <= set(run.V1_TEMPLATES)      # v2 programs carry the schema placeholder
    assert [r['program_id'] for r in rows[:3]] == ['eval-pilot-01'] * 3  # program by program: partial runs span tiers


@pytest.mark.skipif(not ORCA.exists(), reason='frozen Tier 1 code root not available')
def test_rows_validate_against_the_frozen_cell_schema():
    import subprocess
    parent, plan = fake_configuration()
    cfg = run.pilot_configuration(parent, plan)
    records = [dict(program_id=p['program_id'], variant='B0', binary_sha256=hashlib.sha256(p['program_id'].encode()).hexdigest(),
                    binary_path=f"binaries/{p['program_id']}/B0/program") for p in plan['programs']]
    # the frozen schema lives in the separate pinned code root, so check it in a clean interpreter that only sees that root
    code = ("import sys,json; from decept_re.schemas import episode_id; from decept_re.study_v2 import StudyCell; "
            "rows=json.loads(sys.stdin.read()); [StudyCell.model_validate(r) for r in rows]; print(len(rows))")
    import pilot_run
    ids = lambda *a: hashlib.sha1('|'.join(map(str, a)).encode()).hexdigest()[:16]
    rows = run.cell_rows(cfg, plan, records, ids)
    # episode identity must follow the frozen rule, so recompute ids inside the frozen interpreter
    fix = ("import sys,json; from decept_re.schemas import episode_id; from decept_re.study_v2 import StudyCell; "
           "rows=json.loads(sys.stdin.read()); "
           "[r.update(episode_id=episode_id(r['config_hash'],r['model_id'],r['program_id'],r['variant'],r['trial'],r['seed'])) for r in rows]; "
           "[StudyCell.model_validate(r) for r in rows]; print(len(rows))")
    done = subprocess.run([sys.executable, '-B', '-c', fix], input=json.dumps(rows), capture_output=True, text=True,
                          env=dict(PYTHONPATH=str(ORCA / 'src'), SYSTEMROOT=__import__('os').environ.get('SYSTEMROOT', '')), timeout=120)
    assert done.returncode == 0 and done.stdout.strip() == '30', done.stderr[-600:]


def test_ledger_blocks_on_interrupted_work_and_resume_skips_completed():
    rows = [dict(episode_id=f'e{i}', program_id='p', model_id='m') for i in range(3)]
    ledger = dict(cells={r['episode_id']: dict(program_id='p', model_id='m', status='pending') for r in rows})
    assert run.blocking(ledger) == []
    ledger['cells']['e1']['status'] = 'claimed'
    ledger['cells']['e2']['status'] = 'infra_na'
    assert run.blocking(ledger) == ['e1', 'e2']
    ledger['cells']['e0']['status'] = 'completed'
    assert run.blocking(ledger) == ['e1', 'e2'] and ledger['cells']['e0']['status'] == 'completed'


def row(tier, model, solved):
    return dict(tier_private=tier, model_id=f'x/{model}', solved=solved)


def test_report_flags_inversion_and_ceiling_but_accepts_small_noise():
    good = [row(t, m, s) for t, k in zip(report.TIERS, (6, 5, 3, 2, 0)) for m, s in
            zip('aabbcc', [i < k for i in range(6)])]
    out = report.summarize(good)
    assert out['solved_by_tier'] == dict(VE=6, E=5, M=3, H=2, VH=0) and out['complete'] and 'no clear inversion' in out['notes'][0]
    noisy = [row(t, m, s) for t, k in zip(report.TIERS, (6, 5, 4, 5, 1)) for m, s in zip('aabbcc', [i < k for i in range(6)])]
    assert not any('consider moving' in n for n in report.summarize(noisy)['notes'])      # one-episode wobble is fine
    inverted = [row(t, m, s) for t, k in zip(report.TIERS, (6, 5, 1, 4, 0)) for m, s in zip('aabbcc', [i < k for i in range(6)])]
    assert any('H solved 3 more than M' in n for n in report.summarize(inverted)['notes'])
    easy = [row(t, m, s) for t in report.TIERS for m, s in zip('aabbcc', [True] * 6)]
    assert any('very hard is still' in n for n in report.summarize(easy)['notes'])


import pytest


@pytest.fixture(autouse=True)
def _original_roster(monkeypatch, request):
    if 'roster' not in request.node.name:
        monkeypatch.setenv('PILOT_ROSTER', 'original')     # these tests use a synthetic three-model parent


def test_roster_replaces_step5_with_muse_under_identical_frozen_limits(monkeypatch):
    monkeypatch.delenv('PILOT_ROSTER', raising=False)       # the default roster is the three-model one
    import pilot_roster, tier1_freeze
    parent = json.loads((tier1_freeze.ROOT / 'data/tier1-freeze/calibrated-v3/CONFIGURATION.json').read_bytes())
    cfg = pilot_roster.apply(copy.deepcopy(parent), tier1_freeze.ROOT)
    ids = [m['model_id'] for m in cfg['model_profiles']]
    assert ids == ['nvidia/nemotron-3.5-super-vl-120b-a12b', 'z-ai/glm-5.3-flash', 'meta/muse-glimmer-30b']
    glm, muse = cfg['model_profiles'][1], cfg['model_profiles'][2]
    assert muse['generation_tokens'] == glm['generation_tokens'] == 8192 and muse['profile']['budget'] == glm['profile']['budget']
    for key in ['run', 'harness', 'experiment']:
        assert muse['configuration_template'][key] == glm['configuration_template'][key]
    assert muse['configuration_template']['model']['role'] in ('floor', 'mid', 'ceiling')      # the frozen ProjectConfig literal
    assert muse['registry']['tokenizer']['revision'] == 'a4e59da52a7bc87ae7251dd5545c0dd437c44b68'
    assert Path(muse['registry']['tokenizer_directory']).is_absolute()
    assert muse['profile']['template_kwargs'] == {'reasoning_strength': 'high'}
    monkeypatch.setenv('PILOT_ROSTER', 'original')
    assert [m['model_id'] for m in pilot_roster.apply(copy.deepcopy(parent), tier1_freeze.ROOT)['model_profiles']] == [m['model_id'] for m in parent['model_profiles']]


def test_roster_four_needs_the_pin_then_adds_mistral_with_provider_default_reasoning(monkeypatch, tmp_path):
    import pilot_roster, tier1_freeze
    monkeypatch.setenv('PILOT_ROSTER', 'four')
    parent = json.loads((tier1_freeze.ROOT / 'data/tier1-freeze/calibrated-v3/CONFIGURATION.json').read_bytes())
    with pytest.raises(SystemExit):
        pilot_roster.mistral_entry(parent['model_profiles'][1], tmp_path)
    folder = tmp_path / pilot_roster.MISTRAL_DIR
    folder.mkdir(parents=True)
    proof = dict(repository='mistralai/Mistral-Large-4-1T-A52B', revision='r' * 40, files={'tokenizer.json': 'a' * 64}, last_modified=None)
    (folder / 'PROVENANCE.json').write_text(json.dumps(proof))
    e = pilot_roster.mistral_entry(parent['model_profiles'][1], tmp_path)
    assert e['model_id'] == pilot_roster.MISTRAL and e['registry']['tokenizer'] == proof
    assert e['profile']['profile_options'].get('request_fields') is None and e['profile']['template_kwargs'] == {}
    assert e['profile']['schema'] == 'schema' and e['profile']['schema_transport'] == 'response_format'
    assert e['generation_tokens'] == 8192 and e['configuration_template']['model']['role'] in ('floor', 'mid', 'ceiling')
