"""One sealed pre-model memory-stop continuation;no ledger reset or completed-turn replay."""
import os,sys
from pathlib import Path
from .common import ROOT,HERE,Context,load,sha,code_sha,member,bootstrap
from . import recovery as base
EPISODE='912f7c55edb3a92d'
VERSION='hamza-super912f-memory-startup-v1'
ENTRY='portable.tier1_windows.recovery_memory912f'
DEFAULT=ROOT/'data/portable-windows/worker/recoveries/super912f-memory-startup-v1/PLAN.json'

def require_headroom(memory):
    if min(memory['available'],memory['commit_limit']-memory['committed'])<6*1024**3:
        raise ValueError('Need6GiB available RAM/commit headroom before consuming reviewed launch claim;close memory-heavy apps')

def default_plan(context=None):return DEFAULT

def verify(plan_path=DEFAULT,*,context=None):
    path=Path(plan_path).resolve();context=context or Context.installed()
    if path!=DEFAULT.resolve() or sha(path)!=path.with_suffix('.sha256').read_text().strip():raise ValueError('Memory-startup recovery seal differs')
    p=load(path);p['_plan_path']=str(path)
    expected=dict(version=VERSION,episode_id=EPISODE,start_step=0,max_steps=24,remaining_turns=24,prior_api_requests=0,
        prior_tokens_in=0,prior_tokens_out=0,prior_reported_tokens=0,prior_unknown_reserved=0,prior_failed_turn_attempts=0,
        first_resumed_turn_new_attempts=4,max_transport_attempts_per_turn=4,owned_episodes=176,prior_submissions=0,
        max_cumulative_tokens=1100000,cumulative_tokens_remaining=1100000,workspace_files={},workspace_restore_policy='reviewed-read-only-turns-v1',
        exact_vm_resume=False,requires_analysis_review=True,window_accounting_carry_in=dict(requests=0,tokens=0,reasoning=0,unknown_usage_reserved=0))
    if any(p.get(k)!=v for k,v in expected.items()):raise ValueError('Pre-model startup scope/accounting changed')
    if p['code_sha256']!=load(HERE/'SOURCE_AMENDMENT.json')['code_sha256']:raise ValueError('Reviewed source binding differs')
    for n,h in p['code_sha256'].items():
        if code_sha(member(ROOT,n))!=h:raise ValueError('Source changed:'+n)
    for n,h in p['immutable_sha256'].items():
        if sha(member(ROOT,n))!=h:raise ValueError('Evidence changed:'+n)
    stop=load(p['source_stop_path']);claim=p['source_claim_elapsed_s']
    if stop['reason']!='host_memory_pressure_stop' or p['prior_wall_s']!=stop['elapsed_s']-claim or not 0<p['prior_wall_s']<60:
        raise ValueError('Conservative startup-time upper bound differs')
    source=Path(p['source_folder'])
    if any(source.rglob('*-request.json')) or (source/'CHECKPOINT.json').exists() or (source/'RESULT_V2.json').exists():
        raise ValueError('Source no longer matches verified pre-model interruption')
    cfg=load(source/'EPISODE_CONFIGURATION.json');cp=load(p['checkpoint_path'])
    expected_messages=[dict(role='system',content=cfg['harness']['system_prompt']),dict(role='user',content=cfg['harness']['task_prompt'])]
    if [{k:m[k] for k in ('role','content')} for m in cp['messages']]!=expected_messages or cp['step_index']!=0 or cp['tokens_in'] or cp['tokens_out'] or cp['submissions']:
        raise ValueError('Exact frozen initial checkpoint differs')
    from .hamza176 import registered_assignment
    a=registered_assignment('worker-02')
    if p['assignment_sha256']!=a['assignment_sha256'] or sha(p['assignment_path'])!=p['assignment_file_sha256']:raise ValueError('176ownership changed')
    base.reviewed_ledger(load(context.output/'CAMPAIGN_LEDGER.json'),p)
    if len(p['completed_ledger_entries'])!=160:raise ValueError('160completed entries required')
    return p

def prepare(*args,**kwargs):raise ValueError('Offline sealed preparation only;never reuse a spent recovery claim')

def configure(plan_path=DEFAULT):
    p=verify(plan_path)
    os.environ.update(TIER1_WINDOWS_MODEL_SCOPE='worker02-nonmuse-v1',TIER1_WINDOWS_ASSIGNMENT=p['assignment_path'],TIER1_TEAM_ASSIGNMENT=p['assignment_path'])
    from . import hamza176
    retained=hamza176.require_retained
    hamza176.require_retained=lambda a,current:retained(a,base.reviewed_ledger(current,p))
    from .team_worker import configure as team_configure
    runner=team_configure(load(p['assignment_path']));original=runner.ledger_load
    runner.ledger_load=lambda rows:base.reviewed_ledger(original(rows),p)
    import tier1_emh_runtime
    def run_assignment(c,configuration,cell,**kw):
        if cell.episode_id!=EPISODE:raise ValueError('Only exact memory-stop episode may use this review')
        from .recovery_runtime import run_assignment as run
        return run(c,configuration,cell,recovery=p,**kw)
    tier1_emh_runtime.run_assignment=run_assignment
    return runner,p

if __name__=='__main__':
    os.environ['TIER1_WINDOWS_MODEL_SCOPE']='worker02-nonmuse-v1'
    if '--run' in sys.argv or '--worker' in sys.argv:
        from .hamza176 import require_dispatch
        require_dispatch()
    if '--run' in sys.argv:
        bootstrap();import candidate_integration
        memory=candidate_integration.screen.system_memory()
        require_headroom(memory)
    base.main(review=sys.modules[__name__])
