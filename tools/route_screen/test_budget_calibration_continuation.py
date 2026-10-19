"""Offline replay of the observed diagnostic failure and continuation invariants."""
import json
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).parent))
import budget_calibration as old
import budget_calibration_continuation as recovery
old.base.dependencies(old.CODE_ROOT)
from decept_re.kaggle.paper_protocol import parse_paper
from budget_calibration_probe_v2 import probe_messages,require_probe_command


def test_saved_failure_stays_rejected_without_truncation_or_malformed_json():
    body=old.base.load(recovery.PREVIOUS/'serving/super/api/001-probes-response.json')['body']
    assert body['choices'][0]['finish_reason']=='stop'
    calls=parse_paper(body['choices'][0]['message']['content'])
    assert calls[0].name=='shell' and calls[0].arguments['command']!='printf probe'
    with pytest.raises(ValueError): require_probe_command(calls)
    require_probe_command(parse_paper('{"command":"printf probe","reason":"probe"}'))


@pytest.mark.parametrize('text',[
    '{"command":"echo probe","reason":"probe"}',
    '{"command":"printf \'{\\"command\\":\\"printf probe\\"}\'","reason":"probe"}',
    '{"command":"file /task/program","reason":"probe"}',
])
def test_repair_does_not_relax_exact_command_oracle(text):
    with pytest.raises(ValueError): require_probe_command(parse_paper(text))


def test_unambiguous_standalone_and_history_diagnostics():
    simple=probe_messages(False);history=probe_messages(True)
    assert len(simple)==2 and len(history)==5
    assert simple[0]==history[0] and simple[-1]==history[-1]
    assert 'not a reverse-engineering task' in simple[0].content
    assert 'Do not return a command that prints this JSON' in simple[-1].content
    assert json.loads(history[2].content)['command']=='printf ready'
    assert history[3].role=='tool' and history[3].content=='returncode=0; output=ready'
    assert '/task/program' not in ''.join(m.content for m in history)


def test_exact_predecessor_and_no_completed_task_replay():
    plan,summary,ledger=recovery.predecessor()
    assert summary['completed']==0 and ledger==dict(requests=1,tokens=6892,reasoning=6322,unknown_usage_reserved=0)
    assert old.LIMITS['Clean']['seconds']-(summary['elapsed_s']+60)==pytest.approx(280480.219)
    assert old.LIMITS['Clean']['max_requests']-ledger['requests']==14429
    assert old.LIMITS['Clean']['max_api_tokens']-ledger['tokens']==66993108
    assert plan['episode']['turns']==48 and plan['episode']['tokens_including_unknown_reserves']==1100000


def test_runtime_fork_changes_only_probe_and_reviewed_recovery():
    source=(Path(__file__).parent/'budget_calibration_resume_runtime.py').read_text()
    assert 'from budget_calibration_probe_v2 import probe_messages,require_probe_command' in source
    assert "ledger=copy.deepcopy(review['initial_api_ledger'])" in source
    assert "started=time.monotonic()-review['prior_charged_s']" in source
    assert "c.started=base.load(out/'OWNED_JOB.json')['started_monotonic']" in source
    assert "if phase!='Clean': raise ValueError('This continuation admits only Clean')" in source
    # The scientific live episode block must be byte-identical to sealed v1.
    original=(Path(__file__).parent/'budget_calibration.py').read_text()
    a=original[original.index('    for index,cell in enumerate(cells):'):original.index('\n\ndef verified_phase_output')]
    b=source[source.index('    for index,cell in enumerate(cells):'):source.index('\n\ndef verified_phase_output')]
    assert a==b
