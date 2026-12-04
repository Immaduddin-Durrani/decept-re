"""Offline continuation checks: no provider, VM or private answer read."""
import copy
import json
import time
from types import SimpleNamespace

import pytest
import mistral_plus6 as diag
import pilot_run


def qualified():
    pilot_run.base.dependencies(pilot_run.CODE_ROOT)
    from decept_re.schemas import ProjectConfig, episode_id
    from decept_re.study_v2 import StudyCell
    old = diag.read(diag.SOURCE / 'episodes' / diag.OLD_ID / 'RESULT_V2.json')
    value = copy.deepcopy(old['assignment'])
    value['config_hash'] = 'd' * 64
    value['episode_id'] = episode_id(value['config_hash'], value['model_id'], value['program_id'], value['variant'], value['trial'], value['seed'])
    cfg = diag.read(diag.SOURCE / 'episodes' / diag.OLD_ID / 'EPISODE_CONFIGURATION.json')
    cfg['harness']['max_steps'] = 30
    cfg['harness']['task_prompt'] = cfg['harness']['task_prompt'].replace('Budgets: 24 turns', 'Budgets: 30 turns')
    return StudyCell.model_validate(value), ProjectConfig.model_validate(cfg), old


def test_checkpoint_retains_history_usage_and_only_adds_neutral_extension_notice():
    cell, _, _ = qualified()
    old = diag.read(diag.SOURCE / 'episodes' / diag.OLD_ID / 'CHECKPOINT.json')
    cp = diag.continued_checkpoint(cell, dict(notice=diag.NOTICE))
    assert cp.step_index == 24 and cp.episode_id == cell.execution_cell().episode_id
    assert cp.config_hash == cell.config_hash
    assert cp.tokens_in == old['tokens_in'] and cp.tokens_out == old['tokens_out']
    assert [m.model_dump(mode='json') for m in cp.messages[:-1]] == old['messages']
    assert cp.messages[-1].content == diag.NOTICE and cp.submissions == []


def test_real_harness_allows_exactly_six_additional_responses_and_keeps_prior_cost():
    cell, cfg, old = qualified()
    from decept_re.harness.agent import episode
    cp = diag.continued_checkpoint(cell, dict(notice=diag.NOTICE))
    calls, saved = [], []

    class Tools:
        def __init__(self, sandbox, oracle, harness):
            self.deadline = time.monotonic() + harness.max_wall_seconds
            self.submissions = []

    def complete(messages, **kwargs):
        calls.append(kwargs)
        return SimpleNamespace(tokens_in=1, tokens_out=1, text='{}', calls=[], malformed=False)

    row, messages = episode(cell.execution_cell(), cfg, SimpleNamespace(cleanup_seconds=5), None,
        SimpleNamespace(complete=complete, scope_unknown_reserved=102400), git_sha=old['execution']['git_sha'],
        provenance={}, checkpoint=saved.append, resume=cp, prior_wall_s=old['execution']['wall_s'], tool_factory=Tools)
    assert len(calls) == 6 and row.steps == 30 and row.termination_reason == 'budget_steps'
    assert row.resumed and row.tokens_in == cp.tokens_in + 6 and row.tokens_out == cp.tokens_out + 6
    assert row.wall_s >= old['execution']['wall_s']
    assert calls[0]['remaining_tokens'] == 1_100_000 - cp.tokens_in - cp.tokens_out - 102400
    assert [p.step_index for p in saved] == [25, 26, 27, 28, 29, 30]


def test_source_pin_rejects_changed_evidence(tmp_path, monkeypatch):
    source = tmp_path / 'source.json'
    source.write_text('{}')
    plan = tmp_path / 'plan.json'
    plan.write_text(json.dumps(dict(extra_turns=6, max_step=30, notice=diag.NOTICE, source_sha256={str(source): diag.sha(source)})))
    plan.with_suffix('.sha256').write_text(diag.sha(plan))
    monkeypatch.setattr(diag, 'PLAN', plan)
    assert diag.validate()['extra_turns'] == 6
    source.write_text('{"changed": true}')
    with pytest.raises(ValueError, match='Pinned source/evidence changed'):
        diag.validate()


def test_configured_manifest_contains_only_the_requested_hard_episode(monkeypatch):
    from decept_re.schemas import episode_id
    # Restore process-scoped patches after testing so ordinary pilot tests stay isolated.
    keys = ('RUN', 'LEDGER', 'RESULTS', 'REQUESTS', 'TOKENS', 'REQUEST_HEADROOM', 'TOKEN_HEADROOM', 'pilot_configuration', 'cell_rows')
    before = {k: getattr(pilot_run, k) for k in keys}
    env_keys = ('PILOT_RUN_NAME', 'PILOT_ROSTER', 'PILOT_TURNS', 'PILOT_ONLY_MODELS', 'PILOT_SKIP_MODELS', 'PILOT_ONLY_TIERS')
    for key in env_keys:
        monkeypatch.setenv(key, '')
    try:
        pilot = diag.configure(dict(notice=diag.NOTICE, extra_turns=6))
        parent = pilot.rt.core.load(pilot.rt.FREEZE_DIR / 'CONFIGURATION.json')
        plan = diag.read(diag.HOME / 'PLAN.json')
        cfg = pilot.pilot_configuration(parent, plan)
        rows = pilot.cell_rows(cfg, plan, diag.read(diag.HOME / 'assets/BUILD_RECORDS.json'), episode_id)
        assert len(rows) == 1 and rows[0]['program_id'] == 'eval-pilot-08'
        assert cfg['episode']['max_steps'] == 30 and rows[0]['episode_id'] != diag.OLD_ID
        assert pilot.RUN == diag.OUT and pilot.RESULTS.parent != diag.SOURCE
        from decept_re.study_v2 import StudyCell
        from decept_re.schemas import ProjectConfig
        import tier1_episode_calibrated_v3 as bridge
        original_builder = bridge.configuration_for
        try:
            pilot.install_turn_override(30)
            cell = StudyCell.model_validate(rows[0])
            model = next(m for m in cfg['model_profiles'] if m['model_id'] == cell.model_id)
            built = bridge.configuration_for(model, cell)
            expected = diag.read(diag.SOURCE / 'episodes' / diag.OLD_ID / 'EPISODE_CONFIGURATION.json')
            expected['harness']['max_steps'] = 30
            expected['harness']['task_prompt'] = expected['harness']['task_prompt'].replace('Budgets: 24 turns', 'Budgets: 30 turns')
            assert built.model_dump() == ProjectConfig.model_validate(expected).model_dump()
        finally:
            bridge.configuration_for = original_builder
    finally:
        for k, v in before.items():
            setattr(pilot_run, k, v)
