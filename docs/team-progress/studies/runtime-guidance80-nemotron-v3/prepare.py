"""Prepare and audit the medium-only Nemotron follow-up. Never executes tasks."""
import csv
from collections import Counter
import copy
import hashlib
import itertools
import json
from pathlib import Path
import random
import shutil
import sys

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT))
from portable.tier1_windows import guidance96 as old
HOME=Path(__file__).resolve().parent
STUDY='runtime-guidance80-nemotron-v3'
MODEL='nvidia/nemotron-3.5-super-vl-120b-a12b'


def csvout(name,rows):
    with (HOME/name).open('w',encoding='utf-8',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)


def main():
    if (HOME/'FREEZE.json').exists():raise ValueError('Frozen: use a versioned amendment')
    inventory=old.read_csv(old.HOME/'sources/program-inventory.csv')
    programs=[dict(p) for p in inventory if p['tier']=='medium'];assert len(programs)==10
    rng=random.Random(20261124)
    families=sorted({p['family'] for p in programs});assert len(families)==2
    for index,family in enumerate(families):
        group=sorted((p for p in programs if p['family']==family),key=lambda p:p['program']);rng.shuffle(group)
        owners=['worker-02','worker-01','worker-03','worker-03','worker-03'] if index==0 else ['worker-02','worker-01','worker-01','worker-03','worker-03']
        for p,worker in zip(group,owners):p['worker']=worker
    programs.sort(key=lambda p:p['program']);csvout('PROGRAMS.csv',programs)
    _,assets,parent,manifest=old.resolve_inputs()
    prior_model=old.MODEL
    try:old.MODEL=MODEL;settings=old.scientific_settings(parent)
    finally:old.MODEL=prior_model
    old.save(HOME/'PARENT_SETTINGS.json',settings)
    prompts=old.load(old.HOME/'PROMPTS.json');old.save(HOME/'PROMPTS.json',prompts)
    protocol=dict(study_id=STUDY,version=3,date='2026-11-23',model=MODEL,
        status='frozen_before_runs',programs=10,fixed_families=families,conditions=4,trials=2,episodes=80,
        allocation_seed=20261124,schedule_seed=20261125,bootstrap_seed=20261127,
        trial_seed_policy='Preserve original program seed; inherited harness passes program seed + trial to the supported inference request policy. Trials are 0 and 1.',extra_budget_slots=20,extra_slots_policy='unallocated; no automatic replacements',
        primary_question='Does guidance about potentially false runtime clues improve Nemotron accepted-input recovery under misleading output, and by how much?',
        primary='signed guided minus original oracle recovery under misleading output, mean of ten program differences after averaging two trials per cell; improvement, zero or harm are allowed',
        uncertainty='95% bounded-KL over ten program-mean differences; stratified program bootstrap sensitivity',
        sharp_null_test='exact independently randomized within-quartet guidance-label sign flips, conditional on cue positions; assumes no interference',
        secondary=['neutral guidance effect','guidance-by-cue recovery interaction'],secondary_family_size=2,
        infrastructure='same-state continuation under original cumulative caps; unknown if unrecoverable; no fresh-budget replacement',
        missing='full-frame estimate/test withheld for incomplete required cells; publish descriptive complete-program effects and worst/best bounds',
        host_policy='Both fresh four-condition replicate blocks of each program remain on its assigned host; no paused-state transfer',
        interpretation='historically informed medium-only exploratory study; not generalizable to all six families; repeats add no independent programs',
        source_parent_config=parent['config_hash'])
    old.save(HOME/'PROTOCOL.json',protocol)
    parents={}
    for cell in manifest:
        if cell['model_id']!=MODEL:continue
        for cue in ('misleading','neutral'):
            if cell['variant'].endswith('runtime-'+cue):parents[cell['program_id'],cue]=cell
    assignments=[];jobs=[]
    for p in programs:
        for trial in range(2):
            for cue,guidance in itertools.product(('misleading','neutral'),('original','warning')):
                source=parents[p['program'],cue];seed=source['seed']
                eid=hashlib.sha256('|'.join([STUDY,MODEL,p['program'],cue,guidance,str(trial),str(seed)]).encode()).hexdigest()[:16]
                config_hash=old.identity(dict(parent=parent['config_hash'],protocol_sha256=old.digest(HOME/'PROTOCOL.json'),
                    guidance=guidance,system_prompt_sha256=hashlib.sha256(prompts['system_prompts'][guidance].encode()).hexdigest()))
                cell=dict(source,config_hash=config_hash,trial=trial,seed=seed)
                cell['episode_id']=hashlib.sha1('|'.join(str(cell[k]) for k in ('config_hash','model_id','program_id','variant','trial','seed')).encode()).hexdigest()[:16]
                assignments.append(dict(study_id=STUDY,episode_id=eid,worker=p['worker'],program=p['program'],family=p['family'],
                    difficulty='medium',model_id=MODEL,runtime_variant=cue,guidance=guidance,trial=trial,seed=seed,inference_seed_if_supported=seed+trial,
                    parent_tier1_episode_id=source['episode_id'],parent_tier1_condition=source['variant']))
                jobs.append(dict(study_episode_id=eid,parent_cell=source,runtime_cell=cell,system_prompt=prompts['system_prompts'][guidance]))
    csvout('ASSIGNMENTS.csv',assignments);old.save(HOME/'RUNTIME_BINDINGS.json',jobs)
    schedule=[];sequences=Counter();blocks=Counter();rng=random.Random(20261125)
    for trial in range(2):
        order=list(programs);rng.shuffle(order)
        for p in order:
            arms=[r for r in assignments if r['program']==p['program'] and r['trial']==trial];rng.shuffle(arms)
            blocks[p['worker']]+=1
            for position,r in enumerate(arms,1):
                sequences[p['worker']]+=1
                schedule.append(dict(worker=p['worker'],worker_sequence=sequences[p['worker']],worker_block=blocks[p['worker']],
                    block_position=position,episode_id=r['episode_id'],program=p['program'],family=p['family'],difficulty='medium',
                    runtime_variant=r['runtime_variant'],guidance=r['guidance'],trial=trial,wave=trial+1))
    schedule.sort(key=lambda r:(r['worker'],r['worker_sequence']));csvout('SCHEDULE.csv',schedule)
    csvout('OUTCOME_TEMPLATE.csv',[dict(study_episode_id=r['episode_id'],worker=r['worker'],program=r['program'],
        runtime_variant=r['runtime_variant'],guidance=r['guidance'],trial=r['trial'],solved='unknown',turns='') for r in assignments])
    old.save(HOME/'ALLOCATION.json',dict(study_id=STUDY,execution_status='not_started',completed=0,pending=80,solved=0,unsolved=0,
        workers={worker:dict(programs=[p['program'] for p in programs if p['worker']==worker],
            episodes=sum(r['worker']==worker for r in assignments),per_condition=sum(r['worker']==worker for r in assignments)//4)
            for worker in sorted(sequences)}))
    # Isolated copies retain the established stack without rewriting Muse sources.
    for suffix in ('','_runtime','_console','_progress'):
        source=ROOT/f'portable/tier1_windows/guidance96{suffix}.py'
        text=source.read_text().replace('runtime-guidance96-v1',STUDY).replace('guidance96','guidance80').replace('meta/muse-glimmer-30b',MODEL)
        if not suffix:text=text.replace('!= 96','!= 80').replace('Expected 96','Expected 80').replace('GUIDANCE96','NEMOTRON80')
        if suffix=='_console':text=text.replace('Muse ','Nemotron ')
        if suffix=='_runtime':
            text=text.replace('relevant = {k: v for k, v in source_hashes.items()\n                if k.startswith("portable/") and "guidance80" not in k}',
                'relevant = {k:v for k,v in source_hashes.items() if k.rsplit("/",1)[-1] in ("common.py","pause_state.py","pause_runtime.py","vm_handoff.py","qualified-runtime.json","qualified-runtime.zip")}')
            text=text.replace('for previous in sorted(campaign.out.parent.iterdir(), reverse=True):',
                'candidates = list(campaign.out.parent.iterdir())\n    legacy = ROOT / "data/studies/runtime-guidance96-v1" / campaign.out.parent.parent.name / "runs"\n    if legacy.exists(): candidates += list(legacy.iterdir())\n    for previous in sorted(candidates, reverse=True):')
            text=text.replace('not source.is_relative_to((home / "runs").resolve())',
                'not (source.is_relative_to((home / "runs").resolve()) or source.is_relative_to((ROOT / "data/studies/runtime-guidance96-v1" / home.name / "runs").resolve()))')
            text=text.replace('qual_muse_credential','qual_nemotron_credential').replace('Muse','Nemotron')
            text=text.replace('execution = result.execution\n            receipt = {',
                'execution = result.execution\n            from .guidance80_evidence import inventory\n            capture = inventory(record.parent)\n            receipt = {')
            text=text.replace('"program": cell.program_id, "model": cell.model_id,',
                '"program": cell.program_id, "model": cell.model_id,\n                "trial": cell.trial, "seed": cell.seed, "difficulty": "medium",\n                "oracle_labels": [s.oracle_class.value for s in execution.submissions],\n                "request_count": capture["request_count"],\n                "evidence_manifest_sha256": digest(record.parent / "EVIDENCE_MANIFEST.json"),')
        if suffix=='_console':
            text=text.replace('qual_muse_credential','qual_nemotron_credential')
            text=text.replace('"guidance": slot["guidance"] if slot else None,',
                '"guidance": slot["guidance"] if slot else None,\n                "trial": slot["trial"] if slot else None,\n                "wave": slot["wave"] if slot else None,')
            text=text.replace('f"Nemotron {description} | turn=',
                'f"Nemotron {description} | trial={int(slot[\'trial\'])+1 if slot else \'-\'}/2 | turn=')
        if suffix=='_progress':
            text=text.replace('"runtime_variant", "guidance")}', '"runtime_variant", "guidance", "trial")}\n        row.update(worker=worker, study_episode_id=eid)')
            text=text.replace('writer.writeheader(); writer.writerows(data["episodes"])',
                'writer.writeheader(); writer.writerows(dict(row,solved="1" if row["solved"] is True else "0" if row["solved"] is False else "unknown") for row in data["episodes"])')
            text=text.replace('rows.append(row)',
                'for name in ("tokens_in", "tokens_out", "unknown_usage_reserved", "wall_s", "termination", "submissions", "request_count", "system_prompt_sha256", "configuration_hash", "accounting_sha256", "evidence_manifest_sha256"):\n            row[name] = evidence.get(name, "") if row["receipt_verified"] else ""\n        rows.append(row)')
            text=text.replace('"runtime_variant", "guidance", "current_turn",', '"runtime_variant", "guidance", "trial", "wave", "current_turn",')
            text=text.replace("{current['difficulty']} {current['runtime_variant']}","{current['difficulty']} trial={int(current['trial'])+1}/2 {current['runtime_variant']}")
        target=ROOT/f'portable/tier1_windows/guidance80{suffix}.py';target.write_text(text,encoding='utf-8',newline='\n')
    for p in (ROOT/'scripts').glob('*guidance96*.ps1'):
        text=p.read_text().replace('runtime-guidance96-v1',STUDY).replace('guidance96','guidance80').replace('GUIDANCE96','NEMOTRON80')
        (p.with_name(p.name.replace('guidance96','guidance80'))).write_text(text,encoding='utf-8',newline='\n')
    print('Prepared 80 new Nemotron cells, 10 programs, 2 trials; no VM/API calls.')


if __name__=='__main__':main()
