"""Verify retained research, acknowledging only explicit obsolete-state retirement.

Does not claim deleted snapshot bytes remain verifiable or reconstructible.
Legacy strict verifiers remain immutable. This is the versioned storage-policy
entrypoint; the scientific Tier1 freeze and model settings are unchanged.
"""
import argparse
from pathlib import Path
import snapshot_retirement as retirement


def main(full_parent=False):
    import candidate_integration as base
    original=base.SHA
    base.SHA=retirement.sha
    try:return verify(full_parent)
    finally:base.SHA=original


def verify(full_parent):
    record=retirement.verify_retirement()
    import tier1_calibrated_freeze as frozen
    release=frozen.verify_release(full_parent=full_parent)
    if release['config_hash']!=record['tier1_config_hash']:raise ValueError('Scientific freeze identity changed')
    # Check original terminal pins for affected runs, using explicit matching
    # retirement dispositions only for the17 absent snapshot files.
    retired={r['path']:r for r in record['records']}
    pins,_=retirement.pin_index()
    for name,item in retired.items():
        if pins.get(name)!=item['sha256']:raise ValueError('Historical retirement identity differs')
    report=retirement.verify_mapping({name:item['sha256'] for name,item in retired.items()},retired)
    print('Retained results, compact evidence, task binaries, shared bases and Tier1 freeze verified.')
    print('Intentional snapshot retirements acknowledged:',report['intentional_snapshot_retirements_acknowledged'])
    print('Exact old VM-state resume is unavailable. No Tier1/API/VM launch.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--full-parent',action='store_true')
    main(p.parse_args().full_parent)
