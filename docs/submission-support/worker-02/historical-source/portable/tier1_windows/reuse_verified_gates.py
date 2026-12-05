"""Explicit original-PC next-window freshness waiver;historical evidence stays immutable."""
import hashlib,json
from pathlib import Path
from types import FunctionType,SimpleNamespace
from .team_allocation import ROOT,load
SOURCE=ROOT/'data/tier1-campaign/emh30x1-v1/runs/assigned-empty-repair-20261104-173941'

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def without_age(check,receipt):
    # Keep the original integrity/config checks;only evaluate freshness at receipt time.
    historical=SimpleNamespace(time=lambda:receipt['completed_epoch']+1)
    return FunctionType(check.__code__,dict(check.__globals__,time=historical),check.__name__,check.__defaults__,check.__closure__)

def historical_qualification(check):
    validated=FunctionType(check.__code__,dict(check.__globals__,MAX_AGE=float('inf')),check.__name__,check.__defaults__,check.__closure__)
    def reused(config):
        receipt=validated(config)
        return dict(receipt,qualification_current=False,fresh_qualification_waived=True,historical_evidence_revalidated=True)
    return reused

def install(runner):
    roots=ROOT/'data/tier1-campaign/emh30x1-v1/runs'
    candidates=[p for p in roots.iterdir() if p.resolve()!=runner.RUN.resolve() and ((p/'PROCESS.json').exists() or (p/'WORKER_SUMMARY.json').exists())]
    source=max(candidates,key=lambda p:(p/'PROCESS.json' if (p/'PROCESS.json').exists() else p/'WORKER_SUMMARY.json').stat().st_mtime)
    summary=load(source/'WORKER_SUMMARY.json')
    disconnect_review=None
    if __import__('os').environ.get('TIER1_REVIEWED_DISCONNECT')=='muse23-v1':
        from tier1_remote_disconnect_recovery import validate,SOURCE as original_source
        disconnect_review=validate()
        if source.resolve()!=original_source.parents[1].resolve():raise ValueError('Disconnect review not for latest window')
    review_path=source/'REVIEWED_PRESTART_RELEASE.json'
    reviewed=False
    if review_path.exists():
        review=load(review_path)
        reviewed=(review.get('safe_to_relaunch') is True and review.get('worker_summary_sha256')==sha(source/'WORKER_SUMMARY.json') and review.get('error_log_sha256')==sha(source/'ERROR.log') and not (source/'episodes'/review['episode_id']).exists())
    if disconnect_review:reviewed=True
    if (summary.get('status')=='failed' or summary.get('error')) and not reviewed:raise ValueError('Latest previous window failed;review required')
    if not summary.get('cleanup_passed') or not load(source/'FINAL_CLEANUP.json').get('passed'):raise ValueError('Previous window cleanup failed')
    transport=load(source/'TRANSPORT_AMENDMENT.json')
    current=hashlib.sha256((ROOT/'portable/tier1_windows/retry_client.py').read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    if transport.get('client_sha256')!=current and not disconnect_review:raise ValueError('Model transport changed since safe source window;fresh qualification needed')
    import portable.tier1_windows.pause_state as pause
    import check_vm_handoff as handoff
    import tier1_emh_qualify as qualification
    pause_receipt=load(pause.GATE);handoff_receipt=load(handoff.GATE)
    checked_pause=without_age(pause.require_gate,pause_receipt)
    checked_handoff=without_age(handoff.require_gate,handoff_receipt)
    checked_pause();checked_handoff()
    original_check=qualification.current_qualification
    checked_qualification=historical_qualification(original_check)
    historical=checked_qualification(load(runner.FREEZE/'CONFIGURATION.json'))
    pause.require_gate=checked_pause;handoff.require_gate=checked_handoff
    qualification.current_qualification=checked_qualification
    marker=dict(user_authorized=True,fresh_qualification_waived=True,current_streaming_qualification_passed=False,
        previous_safe_window=str(source),previous_safe_summary_sha256=sha(source/'WORKER_SUMMARY.json'),
        historical_qualification_path=historical.get('receipt_path'),historical_completed_epoch=historical.get('completed_epoch'),
        original_vm_completed_epoch=pause_receipt['completed_epoch'],scope='this explicitly requested original-PC window only',
        limits_changed=False,new_probes_or_vm_tests=0,reviewed_prestart_release=reviewed)
    import tier1_emh_episode as episode
    previous_persist=episode.persist_episode
    def persist(output,result,messages):
        annotated=result.model_copy(update={'exposure':dict(result.exposure or {},verified_evidence_reuse=marker)})
        return previous_persist(output,annotated,messages)
    episode.persist_episode=persist
    previous=runner.base.SAVE
    def save(path,value):
        name=Path(path).name
        if isinstance(value,dict) and name in ('TIER1_RUNTIME_PREFLIGHT.json','AUTHORIZATION.json','TRANSPORT_AMENDMENT.json','WORKER_SUMMARY.json','SUMMARY.json'):
            value=dict(value,verified_evidence_reuse=marker)
            if name=='TIER1_RUNTIME_PREFLIGHT.json':value.update(qualification_current=False,note='Fresh VM/streaming qualification waived by user;unchanged historical evidence/integrity revalidated;not a new serving pass.')
        if isinstance(value,dict) and name=='RESULT_V2.json':value=dict(value,exposure=dict(value.get('exposure') or {},verified_evidence_reuse=marker))
        return previous(path,value)
    runner.base.SAVE=save
    old_save=runner.save
    def runner_save(path,value):
        if isinstance(value,dict) and Path(path).name in ('AUTHORIZATION.json','TRANSPORT_AMENDMENT.json','SUMMARY.json'):value=dict(value,verified_evidence_reuse=marker)
        return old_save(path,value)
    runner.save=runner_save
    return marker
