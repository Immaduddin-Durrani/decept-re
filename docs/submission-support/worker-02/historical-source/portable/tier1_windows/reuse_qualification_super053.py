"""One explicitly waived Hamza window. Validate historical evidence;never invent a pass."""
import copy,hashlib,json,time
from pathlib import Path
from .common import ROOT,HERE,Context,load,sha,code_sha,member

HOME=ROOT/'data/portable-windows/worker/recoveries/super053-crash-turn23-assignment-fixed-v3'
POLICY=HOME/'QUALIFICATION_REUSE.json'
VERSION='hamza-super053-user-qualification-waiver-v1'
SAME_EXECUTION=('portable/tier1_windows/retry_client.py','portable/tier1_windows/common.py',
 'portable/tier1_windows/qualify.py','portable/tier1_windows/feedback_view.py',
 'portable/tier1_windows/TOOL_FEEDBACK_PROTOCOL.json','portable/tier1_windows/pause_state.py',
 'portable/tier1_windows/pause_runtime.py','portable/tier1_windows/vm_handoff.py',
 'portable/tier1_windows/qualified-runtime.json')


def verify_policy(context=None):
    c=context or Context.installed()
    if sha(POLICY)!=POLICY.with_suffix('.sha256').read_text().strip():raise ValueError('Qualification waiver seal changed')
    p=load(POLICY)
    if (p['version']!=VERSION or p['worker']!='worker-02' or p['owned']!=211
        or p['episode_id']!='05359ebd5b174123' or p['hours']!=12
        or p['user_authorized'] is not True or p['fresh_qualification_waived'] is not True
        or p['new_serving_pass_claimed'] is not False):raise ValueError('Exact reviewed user waiver required')
    if p['code_sha256']!=load(HERE/'SOURCE_AMENDMENT.json')['code_sha256']:raise ValueError('Waiver source binding differs')
    for n,h in p['code_sha256'].items():
        if code_sha(member(ROOT,n))!=h:raise ValueError('Waiver source changed:'+n)
    for n,h in p['evidence_sha256'].items():
        if sha(member(ROOT,n))!=h:raise ValueError('Historical qualification evidence changed:'+n)
    current=c.binding()
    for kind,path,key in [('vm',p['vm_parent_amendment'],'vm_binding_id'),('stream',p['stream_parent_amendment'],'stream_binding_id')]:
        parent=load(member(ROOT,path))
        historic=dict(current,portable_code_sha256=parent['code_sha256'])
        if hashlib.sha256(json.dumps(historic,sort_keys=True).encode()).hexdigest()!=p[key]:
            raise ValueError('Host/config/credentials-count differs from historical '+kind+' qualification')
        for n in SAME_EXECUTION:
            if p['code_sha256'][n]!=parent['code_sha256'][n]:raise ValueError('Scientific adapter or VM/pause execution changed:'+n)
    vm=load(p['vm_gate_path']);q=load(p['stream_receipt_path'])
    if not vm.get('passed') or vm['binding_id']!=p['vm_binding_id'] or not q.get('passed') or q['binding_id']!=p['stream_binding_id']:
        raise ValueError('Historical passing qualification required')
    if not load(Path(vm['report_path']).parent/'FINAL_CLEANUP.json').get('passed'):raise ValueError('Historical VM cleanup not verified')
    from .pause_state import require_gate
    require_gate()  # Retain the actual full-state gate and its existing age/integrity checks.
    return p


def install():
    import os,sys
    from .common import bootstrap
    bootstrap();p=verify_policy()
    # Bind before importing runner: ASSIGNMENT is captured at module import.
    plan=load(p['plan_path']);assignment=Path(plan['assignment_path']).resolve()
    if (sha(assignment)!=plan['assignment_file_sha256']
        or load(assignment)['assignment_sha256']!=plan['assignment_sha256']):
        raise ValueError('Exact sealed worker02 assignment changed')
    if 'portable.tier1_windows.runner' in sys.modules:
        if sys.modules['portable.tier1_windows.runner'].ASSIGNMENT.resolve()!=assignment:
            raise ValueError('Runner imported before exact assignment binding; use a fresh process')
    os.environ['TIER1_WINDOWS_ASSIGNMENT']=str(assignment)
    os.environ['TIER1_TEAM_ASSIGNMENT']=str(assignment)
    import portable.tier1_windows.qualify as qualification
    def reused(context):
        approved=verify_policy(context)
        q=load(approved['stream_receipt_path'])
        return dict(q,receipt_path=approved['stream_receipt_path'],receipt_sha256=sha(approved['stream_receipt_path']),
            qualification_current=False,current_streaming_qualification_passed=False,
            fresh_qualification_waived=True,historical_evidence_revalidated=True,
            qualification_reuse_policy_sha256=sha(POLICY))
    qualification.require_gates=reused
    import portable.tier1_windows.runner as runner
    if runner.ASSIGNMENT.resolve()!=assignment:raise ValueError('Parent/child assignment binding differs')
    claim=HOME/'LAUNCH_CLAIM.json'
    if runner.RUN.exists() and not (claim.exists() and load(claim)['run_name']==runner.RUN.name):
        raise ValueError('Fresh unique output or exact authorized worker output required')
    if claim.exists() and load(claim)['run_name']!=runner.RUN.name:raise ValueError('Waiver belongs to its consumed one-shot window')
    marker=dict(user_authorized=True,fresh_qualification_waived=True,
        current_streaming_qualification_passed=False,new_serving_pass_claimed=False,
        historical_evidence_revalidated=True,vm_tests_run=0,model_probes_run=0,
        policy_version=VERSION,policy_sha256=sha(POLICY),historical_stream_receipt_sha256=sha(p['stream_receipt_path']),
        scope='One reviewed Hamza12hwindow:checkpoint23 then remaining exact worker02/211 only',
        requires_analysis_review=True,limits_changed=False)
    # Runtime imports the qualification function dynamically, and the worker
    # inherits only this explicit environment opt-in; no receipt is rewritten.
    original_supervise,original_worker=runner.supervise,runner.worker
    def supervise(hours,*args,**kwargs):
        if hours!=12:raise ValueError('User waiver is sealed to12hours')
        return original_supervise(hours,*args,**kwargs)
    def worker(hours,*args,**kwargs):
        if hours!=12:raise ValueError('User waiver is sealed to12hours')
        return original_worker(hours,*args,**kwargs)
    runner.supervise,runner.worker=supervise,worker
    original_save=runner.save
    def save(path,value):
        if isinstance(value,dict) and Path(path).name in ('HOST_BINDING.json','AUTHORIZATION.json','TRANSPORT_AMENDMENT.json','SUMMARY.json'):
            value=dict(value,verified_evidence_reuse=marker)
        return original_save(path,value)
    runner.save=save
    original_base_save=runner.base.SAVE
    def base_save(path,value):
        if isinstance(value,dict) and Path(path).name in ('TIER1_RUNTIME_PREFLIGHT.json','WORKER_SUMMARY.json','SUMMARY.json'):
            value=dict(value,verified_evidence_reuse=marker)
            if Path(path).name=='TIER1_RUNTIME_PREFLIGHT.json':
                value.update(qualification_current=False,current_streaming_qualification_passed=False,
                    note='User waived fresh qualification for this window;historical passing evidence revalidated;no new serving pass.')
        return original_base_save(path,value)
    runner.base.SAVE=base_save
    import tier1_emh_episode as episode
    original_persist=episode.persist_episode
    def persist(output,result,messages):
        result=result.model_copy(update={'exposure':dict(result.exposure or {},verified_evidence_reuse=marker,requires_analysis_review=True)})
        return original_persist(output,result,messages)
    episode.persist_episode=persist
    return marker
