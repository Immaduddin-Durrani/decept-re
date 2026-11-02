"""User-launched ELF/equivalence build, ten resumable three-program E/M/H batches."""
import argparse
import json
from pathlib import Path
import shutil
import time

from tier1_emh_prepare import HOME, ROOT, validate, sha


def batches(plan):
    tiers = {t: sorted([p for p in plan['programs'] if p['tier'] == t], key=lambda p: p['program_id'])
             for t in ('easy', 'medium', 'hard')}
    if {len(v) for v in tiers.values()} != {10}:
        raise ValueError('Expected ten programs per difficulty tier')
    return [[tiers[t][i] for t in tiers] for i in range(10)]


def verified(folder, programs):
    summary = json.loads((folder / 'SUMMARY.json').read_bytes())
    if summary.get('status') != 'emh_batch_verified':
        raise ValueError('Existing partial batch requires review; never overwrite or auto-replay')
    rows = json.loads((folder / 'BUILD_RECORDS.json').read_bytes())
    expected = {(p['program_id'], variant) for p in programs for variant in p['selected_variants']}
    if len(rows) != 30 or {(r['program_id'], r['variant']) for r in rows} != expected:
        raise ValueError('Batch must contain exactly the selected 30 physical binaries')
    for row in rows:
        path = (folder / row['binary_path']).resolve()
        if not path.is_relative_to(folder.resolve()) or path.is_symlink() or sha(path) != row['binary_sha256']:
            raise ValueError('Completed batch binary changed')
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=int, choices=range(1, 11))
    parser.add_argument('--all', action='store_true')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--confirm')
    args = parser.parse_args()
    if args.all == bool(args.batch):
        parser.error('Choose --all or one --batch')
    plan = validate()
    selected = list(range(1, 11)) if args.all else [args.batch]
    if args.check:
        print('Source pins passed. Selected batches:', selected, '| no VM/API calls.')
        return
    phrase = 'BUILD EMH ALL' if args.all else f'BUILD EMH {args.batch}'
    if args.confirm != phrase:
        parser.error('Exact user confirmation required')
    import candidate_integration as base
    from tier1_freeze import CODE_ROOT
    import tier1_campaign_runtime as runtime
    with runtime.core.exclusive_lock(ROOT / 'data/pilot-harder/capability-v1/ACTIVE.lock'):
        if base.screen.active_qemu():
            raise RuntimeError('Another guest is active; preserve it')
        if shutil.disk_usage(ROOT).free < 16 * 1024**3:
            raise RuntimeError('Need 16 GiB free disk before compiler work')
        base.dependencies(CODE_ROOT)
        from tier1_emh_materials import build
        for number in selected:
            validate()
            folder = HOME / 'assets' / f'batch-{number}'
            if folder.exists():
                verified(folder, batches(plan)[number - 1])
                print(f'Batch {number} already verified; skipped without rebuilding.', flush=True)
                continue
            folder.mkdir(parents=True)
            started = time.monotonic()
            def event(**value):
                print(f"batch {number} | {value.get('completed')}/{value.get('total')} | {value.get('program_id')} | {value.get('variant')}", flush=True)
            try:
                rows, _ = build(CODE_ROOT, folder, ROOT, json.loads(Path(plan['contract_path']).read_bytes()),
                    started + 3480, event, programs=batches(plan)[number - 1])
                validate()
                summary = dict(status='emh_batch_verified', binaries=len(rows), programs=3,
                               elapsed_s=time.monotonic() - started, model_api_calls=0)
            except BaseException:
                (folder / 'SUMMARY.json').write_text(json.dumps(dict(status='failed_preserve_partial', model_api_calls=0)))
                raise
            (folder / 'SUMMARY.json').write_text(json.dumps(summary, indent=2))
            verified(folder, batches(plan)[number - 1])
        existing = [HOME / 'assets' / f'batch-{i}' for i in range(1, 11)]
        if all((p / 'SUMMARY.json').exists() for p in existing):
            rows, controls = [], {}
            for number, folder in enumerate(existing, 1):
                private = json.loads((folder / 'PRIVATE_CONTROLS.json').read_bytes())
                if controls.keys() & private.keys():
                    raise ValueError('Duplicate program controls across batches')
                controls.update(private)
                for row in verified(folder, batches(plan)[number - 1]):
                    value = dict(row, binary_path=f'{folder.name}/' + row['binary_path'])
                    rows.append(value)
            (HOME / 'assets/BUILD_RECORDS.json').write_text(json.dumps(rows, indent=2))
            (HOME / 'assets/PRIVATE_CONTROLS.json').write_text(json.dumps(controls, indent=2))
            (HOME / 'assets/SUMMARY.json').write_text(json.dumps(dict(status='emh_assets_verified', programs=30, binaries=300,
                tier1_frozen=False, tier1_launch_authorized=False), indent=2))
            print('All 30 programs and 300 selected cue variants verified. Scientific freeze remains pending.', flush=True)


if __name__ == '__main__':
    main()
