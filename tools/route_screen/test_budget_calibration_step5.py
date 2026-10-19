"""Saved timeout diagnosis, passed-probe reuse and unchanged budget checks."""
import copy
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).parent))
import budget_calibration as old
import budget_calibration_step5_continuation as recovery
old.base.dependencies(old.CODE_ROOT)


def test_exact_timeout_and_saved_successes_are_reusable():
    assert all((old.ROOT/name).is_file() for name in recovery.FILES)
    plan,summary,ledger=recovery.predecessor()
    assert summary['completed']==0 and summary['cleanup_passed']
    assert ledger==dict(requests=6,tokens=7798,reasoning=6524,unknown_usage_reserved=20480)
    assert old.LIMITS['Clean']['seconds']-(summary['elapsed_s']+60)==pytest.approx(279737.797)
    assert old.LIMITS['Clean']['max_requests']-ledger['requests']==14424
    assert old.LIMITS['Clean']['max_api_tokens']-ledger['tokens']-ledger['unknown_usage_reserved']==66971722


def test_total_probe_window_leaves_room_for_single_existing_timeout_retry():
    from test_qualification_retry import setup
    from decept_re.llm.local import ModelDeadlineExceeded
    # Original terminal deadline classification cannot be retried.
    _,_,ledger,call=setup([ModelDeadlineExceeded('episode_deadline_timeout')],seconds=300)
    with pytest.raises(ModelDeadlineExceeded): call()
    assert ledger['requests']==1
    # With a longer logical window, a 300s request timeout can use the existing
    # retry path without extending the batch or per-request timeout.
    client,state,ledger,call=setup([dict(request_timeout=True,elapsed=300)],seconds=660)
    assert call()=='ok'
    assert client.request_timeout==300 and ledger['requests']==2
    assert ledger['unknown_usage_reserved']==16384 and state.calls[1]['timeout']==345
    assert 2*300+15+2*3<660


def test_runtime_preserves_actual_episode_loop_and_cumulative_clock():
    folder=Path(__file__).parent
    old_source=(folder/'budget_calibration_resume_runtime.py').read_text()
    new=(folder/'budget_calibration_step5_runtime.py').read_text()
    start='    for index,cell in enumerate(cells):';end='\n\ndef verified_phase_output'
    assert old_source[old_source.index(start):old_source.index(end)]==new[new.index(start):new.index(end)]
    assert 'timeout=660,remaining_tokens=1000000' in new
    assert 'c.need(1320)' in new and "if name in review_reuse['reuse_serving']" in new
    assert "ledger=copy.deepcopy(review['initial_api_ledger'])" in new
    assert "started=time.monotonic()-review['prior_charged_s']" in new
    assert "c.event('SERVING_REUSED'" in new


def test_inconsistent_saved_pass_is_rejected(monkeypatch):
    read=recovery.base.load
    def broken(path):
        value=read(path)
        if str(path).endswith('serving\\glm\\SERVING_CHECK.json') or str(path).endswith('serving/glm/SERVING_CHECK.json'):
            value=copy.deepcopy(value);value['passed']=False
        return value
    monkeypatch.setattr(recovery.base,'load',broken)
    with pytest.raises(ValueError,match='passed serving'): recovery.predecessor()
