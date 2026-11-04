"""Explicit user-requested single-window qualification waiver;never fabricates a pass."""
import hashlib,json,os,sys,time
from pathlib import Path
import tier1_emh_stream4_v2_recovery as recovery
ROOT=recovery.ROOT


def waiver_validator(original):
    from types import FunctionType
    def waived(configuration):
        check=FunctionType(original.__code__,dict(original.__globals__,MAX_AGE=48*3600))
        receipt=check(configuration)
        return dict(receipt,history_qualification_waived=True,qualification_current=False)
    return waived


def main():
    if '--history-waiver' in sys.argv:sys.argv.remove('--history-waiver')
    elif not ('--worker' in sys.argv and os.environ.get('TIER1_HISTORY_WAIVER')=='explicit-user-one-window'):raise SystemExit('Explicit --history-waiver required')
    # Preserve receipt provenance without modifying qualification policy globally or on disk.
    import tier1_emh_qualify as qualification
    original_check=qualification.current_qualification
    qualification.current_qualification=waiver_validator(original_check)
    configure=recovery.configure
    def configured(plan):
        runner=configure(plan)
        supervise=runner.supervise
        def wrapped_supervise(*a,**kw):
            kw['worker_entry']=Path(__file__)
            return supervise(*a,**kw)
        runner.supervise=wrapped_supervise
        original_save=recovery.base.SAVE
        marker=dict(user_authorized=True,history_checks_waived=True,current_streaming_qualification_passed=False,older_successful_receipt_max_age_hours=48,scope='this explicit window only',launcher_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
        def save(path,value):
            name=Path(path).name
            if isinstance(value,dict) and name in ('AUTHORIZATION.json','TIER1_RUNTIME_PREFLIGHT.json','WORKER_SUMMARY.json','SUMMARY.json','TRANSPORT_AMENDMENT.json'):
                value=dict(value,qualification_waiver=marker)
                if name=='TIER1_RUNTIME_PREFLIGHT.json':
                    value.update(qualification_current=False,history_qualification_waived=True,note='Current history/qualification freshness waived by explicit user amendment;older genuine qualification revalidated;VM/integrity gates enforced.')
            if isinstance(value,dict) and name=='RESULT_V2.json':
                value=dict(value,exposure=dict(value.get('exposure') or {},qualification_waiver=marker))
            return original_save(path,value)
        original_runner_save=runner.save
        def runner_save(path,value):
            if isinstance(value,dict) and Path(path).name in ('AUTHORIZATION.json','TRANSPORT_AMENDMENT.json'):
                value=dict(value,qualification_waiver=marker)
            return original_runner_save(path,value)
        runner.save=runner_save
        recovery.base.SAVE=save
        return runner
    recovery.configure=configured
    # Parent process plus child worker only;does not change the user's shell environment.
    os.environ['TIER1_HISTORY_WAIVER']='explicit-user-one-window'
    return recovery.main()

if __name__=='__main__':main()
