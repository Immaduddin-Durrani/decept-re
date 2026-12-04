"""Prepare immutable copies and flat analysis inputs from saved completion reports."""
from pathlib import Path
import csv,hashlib,json,shutil,subprocess,sys
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT))
from portable.tier1_windows.guidance80 import HOME,ROOT,load,digest,verify
verify()
PAPER=ROOT/'paper/tier1-20261115';DEST=PAPER/'supplement/guidance';DEST.mkdir(parents=True,exist_ok=True)
BACKUP=Path(__file__).parent/'overleaf-before-study2.tex'
if not BACKUP.exists():BACKUP.write_bytes((PAPER/'overleaf-main.tex').read_bytes())
REPO=Path('C:/Users/27880/AppData/Local/Temp/decept-re-evidence-handoff-20261122')
paths={'worker-01':'docs/team-progress/studies/runtime-guidance80-nemotron-v3/progress/worker-01/20261124-complete24.json',
       'worker-02':'docs/team-progress/studies/runtime-guidance80-nemotron-v3/progress/worker-02/20261124-completion-progress.json',
       'worker-03':'docs/team-progress/studies/runtime-guidance80-nemotron-v3/progress/worker-03/20261125-COMPLETE40.json'}
rows={};sources={};cold=set();full=set()
for worker,path in paths.items():
    blob=subprocess.check_output(['git','show','5c92463:'+path],cwd=REPO);report=json.loads(blob)
    assert report['study_id']=='runtime-guidance80-nemotron-v3' and report['protocol_sha256']==digest(HOME/'PROTOCOL.json')
    p=DEST/'sources'/(worker+'.json');p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(blob)
    sources[worker]={'commit':'5c92463f4fd04c5c1c0c57db8cc7b12a35bc8a66','source_path':path,'saved_as':p.relative_to(PAPER).as_posix(),'sha256':hashlib.sha256(blob).hexdigest()}
    for e in report['episodes']:
        eid=e['study_episode_id'];assert eid not in rows and type(e['solved'])is bool
        if worker!='worker-03':assert any(s=='correct' for s in e['oracle_labels'])==e['solved']
        rows[eid]=e
for n in ['ASSIGNMENTS.csv','SCHEDULE.csv','PROGRAMS.csv','PROTOCOL.json','PROMPTS.json','analyze.py','FREEZE.json']:
    p=DEST/'frozen'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((HOME/n).read_bytes())
with (HOME/'ASSIGNMENTS.csv').open(encoding='utf-8-sig',newline='')as f:assign=list(csv.DictReader(f))
assert set(rows)=={a['episode_id'] for a in assign} and len(rows)==80
h=ROOT/'data/studies/runtime-guidance80-nemotron-v3/worker-03';ledger=load(h/'LEDGER.json')
def is_cold(v):
    if isinstance(v,dict):return v.get('exact_vm_resume') is False or any(is_cold(x) for x in v.values())
    if isinstance(v,list):return any(is_cold(x) for x in v)
    return False
exports=[]
for a in assign:
    e=rows[a['episode_id']]
    for k in ['worker','program','runtime_variant','guidance','trial']:assert str(e[k])==str(a[k]),(a['episode_id'],k)
    resumed=e.get('resumed',False);is_cold_resume=False
    if a['worker']=='worker-03':
        entry=ledger['cells'][a['episode_id']];rc=load(h/'receipts'/f"{a['episode_id']}.json");assert digest(h/'receipts'/f"{a['episode_id']}.json")==entry['receipt_sha256']
        p=Path(entry['run'])/rc['result_relative_to_run'];record=load(p);ex=record['execution']
        assert digest(p)==e['result_sha256'] and digest(Path(entry['run'])/rc['transcript_relative_to_run'])==e['transcript_sha256']
        assert ex['infra_error'] is None and ex['outcome']==e['solved'] and any(s['oracle_class']=='correct' for s in ex['submissions'])==e['solved']
        resumed=ex['resumed'];is_cold_resume=is_cold(record.get('exposure'))
    if is_cold_resume:cold.add(a['episode_id'])
    elif resumed:full.add(a['episode_id'])
    exports.append(dict(study_episode_id=a['episode_id'],worker=a['worker'],program=a['program'],family=a['family'],runtime_variant=a['runtime_variant'],guidance=a['guidance'],trial=a['trial'],solved=int(e['solved']),turns=e['turns'],submissions=e['submissions'],termination=e['termination'],tokens_in=e['tokens_in'],tokens_out=e['tokens_out'],unknown_usage_reserved=e['unknown_usage_reserved'],wall_s=e['wall_s'],resumed=int(resumed),cold_continuation=int(is_cold_resume),full_state_pause=int(bool(resumed) and not is_cold_resume),result_sha256=e['result_sha256'],transcript_sha256=e['transcript_sha256'],accounting_sha256=e['accounting_sha256'],system_prompt_sha256=e['system_prompt_sha256'],configuration_hash=e['configuration_hash'],evidence_manifest_sha256=e['evidence_manifest_sha256'],source_report_sha256=sources[a['worker']]['sha256']))
assert len(cold)==3 and len(full)==2
with (DEST/'outcomes.csv').open('w',encoding='utf-8',newline='')as f:
    w=csv.DictWriter(f,fieldnames=list(exports[0]));w.writeheader();w.writerows(exports)
provenance={'study_id':'runtime-guidance80-nemotron-v3','source_reports':sources,'cold_continuation_ids':sorted(cold),'full_state_pause_ids':sorted(full),'counts':{'episodes':80,'solved':sum(e['solved'] for e in exports),'unsolved':sum(not e['solved'] for e in exports)},'selection':'All80registered outcomes;none substituted or reclassified. This complete recorded-outcome analysis includes three cold continuations outside the frozen same-state requirement. Conformity sensitivity treats those observations as unknown.','verification':'Peer-published original verification receipts;local40 original hashes/outcomes rechecked. This coordinator does not hold peer raw transcripts.','request_capture':'Stored payloads are credential-scrubbed; preserve pre-scrub hash caveat and nonreturned/partial responses. No exact wire replay claim.'}
(DEST/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n',encoding='utf-8')
print('Prepared80unique records,3cold continuations,2full-state continuations;frozen copies preserved.')
