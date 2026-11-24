"""Explicit saved-state study launch with cumulative resumed-turn display."""
import argparse
from pathlib import Path
from .guidance80 import bind,load

def display_turns(folder,previous,resume_steps):
    return max(previous(folder),resume_steps.get(folder.name,0))

def install_display():
    from . import guidance80_console
    original=guidance80_console.install_console
    def install(campaign,ledger,jobs):
        steps={rid:load(Path(receipt['path']))['checkpoint']['step_index']
               for rid,receipt in getattr(campaign,'pause_receipts',{}).items()}
        previous=guidance80_console.completed_turns
        guidance80_console.completed_turns=lambda folder:display_turns(folder,previous,steps)
        original(campaign,ledger,jobs)
    guidance80_console.install_console=install

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker',choices=['worker-01','worker-02','worker-03'],default='worker-03')
    parser.add_argument('--run',action='store_true');parser.add_argument('--hours',type=float,default=24);parser.add_argument('--confirm')
    args=parser.parse_args();binding=bind(args.worker);binding['credential_policy']='configured'
    if not args.run:
        print('PASS offline: frozen assignments/settings verified; no VM/API calls.');return
    if not 4<=args.hours<=24 or args.confirm!=f'AUTHORIZE NEMOTRON80 {args.worker} {args.hours:.2f}H':
        parser.error('Exact authorized window required')
    from .common import bootstrap
    bootstrap()
    from .guidance80_stream_fix import install as stream_fix
    stream_fix();install_display()
    from .guidance80_runtime import run
    run(binding,args.hours)

if __name__=='__main__':main()
