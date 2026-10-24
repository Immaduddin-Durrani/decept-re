"""No VM/API; prove path scope and fail-closed retirement verification."""
from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).parent))
import snapshot_retirement as r


def test_only_explicit_17_snapshots_can_be_selected(tmp_path):
    paths=[r.allowed(tmp_path,run,eid,role) for run,(eid,roles) in r.TARGETS.items() for role in roles]
    assert len(paths)==17 and len(set(paths))==17
    assert all(p.is_relative_to(tmp_path/'data/tier0-budget-calibration/v1/runs') for p in paths)
    run,(eid,roles)=next(iter(r.TARGETS.items()))
    for args in [('unknown',eid,roles[0]),(run,'../../bases',roles[0]),(run,eid,'base'),(run,eid,'../oracle')]:
        with pytest.raises(ValueError):r.allowed(tmp_path,*args)


def test_retirement_acknowledges_loss_without_excusing_missing_results(tmp_path):
    state=tmp_path/'old-state.qcow2';state.write_bytes(b'old vm state')
    result=tmp_path/'RESULT_V2.json';result.write_bytes(b'important result')
    mapping={str(state):r.sha(state),str(result):r.sha(result)}
    assert r.verify_mapping(mapping)['retained_content_verified']==2
    state.unlink()
    with pytest.raises(ValueError):r.verify_mapping(mapping)
    retired={str(state):dict(sha256=mapping[str(state)],exact_resume_relinquished=True)}
    assert r.verify_mapping(mapping,retired)==dict(retained_content_verified=1,intentional_snapshot_retirements_acknowledged=1)
    result.unlink()
    with pytest.raises(ValueError):r.verify_mapping(mapping,retired)


@pytest.mark.parametrize('bad', ['wrong_hash','no_loss_disclosure','evidence_tamper'])
def test_changed_hash_or_evidence_never_passes(tmp_path,bad):
    state=tmp_path/'old-state.qcow2';state.write_bytes(b'vm')
    evidence=tmp_path/'CHECKPOINT.json';evidence.write_bytes(b'checkpoint')
    mapping={str(state):r.sha(state),str(evidence):r.sha(evidence)};state.unlink()
    retired={str(state):dict(sha256=mapping[str(state)],exact_resume_relinquished=True)}
    if bad=='wrong_hash':retired[str(state)]['sha256']='0'*64
    if bad=='no_loss_disclosure':retired[str(state)]['exact_resume_relinquished']=False
    if bad=='evidence_tamper':evidence.write_bytes(b'changed checkpoint')
    with pytest.raises(ValueError):r.verify_mapping(mapping,retired)


def test_completed_manifest_rejects_unapproved_or_uncompleted_retirement(tmp_path,monkeypatch):
    monkeypatch.setattr(r,'ROOT',tmp_path)
    records=[dict(path=str(r.allowed(tmp_path,run,eid,role)),role=role,sha256='a'*64,exact_resume_relinquished=True)
        for run,(eid,roles) in r.TARGETS.items() for role in roles]
    evidence=tmp_path/'RESULT_V2.json';evidence.write_bytes(b'kept')
    manifest=tmp_path/'RETIREMENT.json'
    r.save(manifest,dict(version='snapshot-retirement-v1',records=records,protected_sha256={str(evidence):r.sha(evidence)}))
    manifest.with_suffix('.sha256').write_text(r.sha(manifest))
    r.save(tmp_path/'SUMMARY.json',dict(status='completed',manifest_sha256=r.sha(manifest),snapshots_retired=17))
    assert len(r.verify_retirement(manifest)['records'])==17
    r.save(tmp_path/'SUMMARY.json',dict(status='verified_before_delete',manifest_sha256=r.sha(manifest),snapshots_retired=17))
    with pytest.raises(ValueError):r.verify_retirement(manifest)
    r.save(tmp_path/'SUMMARY.json',dict(status='completed',manifest_sha256=r.sha(manifest),snapshots_retired=17))
    # Snapshot reappearance is never silently treated as retired.
    p=Path(records[0]['path']);p.parent.mkdir(parents=True);p.write_bytes(b'unexpected')
    with pytest.raises(ValueError):r.verify_retirement(manifest)
