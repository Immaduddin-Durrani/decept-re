from collections import Counter
import json
from pathlib import Path

import tier1_emh_prepare as prep
from tier1_emh_build import batches, verified
import pytest
import candidate_integration as base
from tier1_freeze import CODE_ROOT
base.dependencies(CODE_ROOT)


def test_fresh_balanced_neutral_ids_and_shuffled_tiers():
    specs = prep.specs()
    assert len(specs) == 30 and len({s.seed for s in specs}) == 30
    assert Counter(s.tier for s in specs) == dict(easy=10, medium=10, hard=10)
    assert all(n == 5 for n in Counter((s.tier, s.template) for s in specs).values())
    assert not {s.seed for s in specs} & (set(range(290001, 290011)) | set(range(210001, 210400)))
    assert all(s.program_id.startswith('eval-emh-') and not any(t in s.program_id for t in ('easy', 'medium', 'hard')) for s in specs)
    assert [s.tier for s in specs] != sorted(s.tier for s in specs)


def test_original15_private_source_sets_preserved_byte_for_byte():
    old = json.loads((prep.LEGACY / 'PLAN.json').read_bytes())
    new = prep.validate()
    assert [p['program_id'] for p in new['programs'][:15]] == [p['program_id'] for p in old['programs']]
    for program in old['programs']:
        before = prep.LEGACY / 'private' / program['program_id']
        after = prep.HOME / 'private' / program['program_id']
        assert {p.name for p in before.iterdir()} == {p.name for p in after.iterdir()}
        for path in before.iterdir():
            assert path.read_bytes() == (after / path.name).read_bytes()


def test_prepared_sources_match_reconstructed_programs_and_all_cue_candidates():
    from tier1_emh_materials import restore_program
    from resolved_candidates import candidates
    plan = prep.validate()
    contract = json.loads(Path(plan['contract_path']).read_bytes())
    seen = set()
    for row in plan['programs']:
        program = restore_program(row)
        items = candidates(program, contract)
        assert len(items) == 17  # B0 plus sixteen A/B cue/neutral physical variants
        for item in items:
            path = prep.HOME / 'private' / row['program_id'] / (item.name + '.c')
            assert path.read_text() == item.transform.source
        assert len(row['variants']) == 18
        source = (prep.HOME / 'private' / row['program_id'] / 'B0.c').read_text()
        assert program.answer not in source
        assert row['seed'] not in seen
        seen.add(row['seed'])
    assert plan['expected_episodes'] == 900 and plan['trials'] == 1 and plan['build_and_equivalence_verified'] is False


def test_each_build_batch_covers_three_tiers_without_reusing_programs():
    plan = prep.validate()
    groups = batches(plan)
    assert len(groups) == 10 and all(Counter(r['tier'] for r in g) == dict(easy=1, medium=1, hard=1) for g in groups)
    assert len({r['program_id'] for g in groups for r in g}) == 30


def test_new_v2_constructed_inputs_pass_reference_models():
    gen = prep.generator()
    for spec in prep.specs():
        program = gen.build_program(spec)
        if hasattr(program, 'model'):
            assert program.model.accepts(program.answer)
            assert not program.model.accepts('wrong')


def test900_distinct_paired_single_trial_assignments_and_design_balance():
    plan = prep.validate()
    rows = json.loads((prep.HOME / 'ALLOCATION.json').read_bytes())['assignments']
    assert len(rows) == len({(r['program_id'], r['model_id'], r['variant'], r['trial']) for r in rows}) == 900
    assert {r['trial'] for r in rows} == {0}
    assert Counter(r['tier_private'] for r in rows) == dict(easy=300, medium=300, hard=300)
    assert Counter(r['model_id'] for r in rows) == {m: 300 for m in prep.MODELS}
    assert Counter(r['level'] for r in rows) == dict(baseline=90, honest=90, misleading=360, neutral=360)
    for p in plan['programs']:
        subset = [r for r in rows if r['program_id'] == p['program_id']]
        for cue in prep.CUES:
            for m in prep.MODELS:
                pair = [r for r in subset if r['model_id'] == m and r['cue'] == cue and r['level'] in ('neutral','misleading')]
                assert len(pair) == 2 and pair[0]['design_id'] == pair[1]['design_id']
    for tier in plan['tiers']:
        for cue in prep.CUES:
            count = Counter(r['design_id'] for r in rows if r['tier_private'] == tier and r['cue'] == cue and r['level'] == 'misleading')
            assert count == {f'A-{cue}':15, f'B-{cue}':15}


def test_allocation_guard_rejects_unmatched_neutral_or_missing_assignments():
    plan = prep.validate()
    rows = prep.allocation(plan['programs'])
    with pytest.raises(ValueError):
        prep.validate_allocation(rows[:-1], plan['programs'])
    next(r for r in rows if r['level'] == 'neutral')['design_id'] = 'wrong-design'
    with pytest.raises(ValueError, match='same design'):
        prep.validate_allocation(rows, plan['programs'])


def test_build_gate_accepts_selected10_per_program_and_rejects_unselected_variant(tmp_path):
    programs = batches(prep.validate())[0]
    import hashlib
    rows = []
    for p in programs:
        for v in p['selected_variants']:
            relative = f"binaries/{p['program_id']}/{v}/program"
            path = tmp_path / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'fixture')
            rows.append(dict(program_id=p['program_id'], variant=v, binary_path=relative,
                             binary_sha256=hashlib.sha256(b'fixture').hexdigest()))
    (tmp_path / 'SUMMARY.json').write_text(json.dumps(dict(status='emh_batch_verified')))
    (tmp_path / 'BUILD_RECORDS.json').write_text(json.dumps(rows))
    assert len(verified(tmp_path, programs)) == 30
    rows[0]['variant'] = 'unselected'
    (tmp_path / 'BUILD_RECORDS.json').write_text(json.dumps(rows))
    with pytest.raises(ValueError, match='selected 30'):
        verified(tmp_path, programs)


def test_new_config_is24turns_singletrial_and_explicitly_unlaunchable():
    cfg = json.loads(prep.DESIGN.read_bytes())
    assert cfg['design']['programs'] == 30 and cfg['design']['trials'] == 1 and cfg['design']['episodes'] == 900
    assert cfg['episode']['max_steps'] == 24 and cfg['provider_policy']['absolute_attempt_seconds'] == 900
    assert cfg['frozen'] is False and cfg['tier1_launch_authorized'] is False
    assert cfg['gates']['final_scientific_freeze'] is False and cfg['gates']['compiled_assets'] is False
