"""Qualified NON-MUSE-ONLY Hamza176window;held Muse ledger/state is never projected/claimed."""
import argparse,os,sys
from .common import Context,bootstrap,load
from . import hamza176
from .model_scope import NONMUSE,require_assignment_scope


def configure():
    os.environ['TIER1_WINDOWS_MODEL_SCOPE']=NONMUSE
    a=hamza176.registered_assignment('worker-02');context=Context.installed()
    hamza176.require_retained(a,load(context.output/'CAMPAIGN_LEDGER.json'))
    info=require_assignment_scope(context,a,load(context.output/'CAMPAIGN_LEDGER.json'))
    path=hamza176.HOME/'worker-02.json'
    os.environ.update(TIER1_WINDOWS_ASSIGNMENT=str(path.resolve()),TIER1_TEAM_ASSIGNMENT=str(path.resolve()))
    from .team_worker import configure as team_configure
    runner=team_configure(a)
    if runner.ASSIGNMENT.resolve()!=path.resolve():raise ValueError('NonMuse supervisor/worker assignment differs')
    return runner,info


def main():
    parser=argparse.ArgumentParser(description=__doc__);group=parser.add_mutually_exclusive_group(required=True)
    for mode in ('check','run','worker'):group.add_argument('--'+mode,action='store_true')
    parser.add_argument('--hours',type=float,default=12);parser.add_argument('--confirm');parser.add_argument('--require-qualified',action='store_true');args=parser.parse_args()
    if not 4<=args.hours<=18:parser.error('Hours4..18')
    os.environ['TIER1_WINDOWS_MODEL_SCOPE']=NONMUSE;bootstrap();context=Context.installed();context.verify()
    runner,info=configure()
    if args.check:
        if args.require_qualified:
            from .qualify import require_gates
            from .pause_state import require_gate
            try:require_gates(context);require_gate()
            except (ValueError,FileNotFoundError):
                print('Matching scoped VM/stream qualification required;no work launched.');sys.exit(2)
        print('PASS exact176ownership,source-bound two-model filter,13Museheld;'+('matching scoped VM/stream gates valid.' if args.require_qualified else 'qualification required before dispatch.'));return
    hamza176.require_dispatch()
    from .qualify import require_gates
    from .pause_state import require_gate
    require_gates(context);require_gate()
    if args.worker:return runner.worker(args.hours,None,False,False)
    if args.confirm!=f'AUTHORIZE WORKER02 NONMUSE WINDOW {args.hours:.2f}H':parser.error('Exact scoped-window authorization required')
    return runner.supervise(args.hours,None,False,False,worker_module='portable.tier1_windows.nonmuse_tail176')

if __name__=='__main__':main()
