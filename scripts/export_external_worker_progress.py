"""User-authorized transcript publication copies; original private evidence is read-only."""
import argparse
import csv
import io
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/external_study'))
import episode_state as state
import turn_log


def export(worker,destination):
    home=state.HOME/worker;ledger_path=home/'LEDGER.json';before=ledger_path.read_bytes();ledger=json.loads(before)
    rows={r['episode_id']:r for r in state.assignment()[1]};destination=Path(destination)
    if destination.exists():raise ValueError('Use a new dated publication destination; do not overwrite a snapshot')
    # Match configured secret values without printing them or exporting headers.
    import episode_bridge
    episode_bridge.context()
    from mistral_stream_probe import credentials
    from post60_format_runtime import redact_record
    keys=credentials()
    def sanitized(value):
        for key in keys:value=redact_record(value,key)
        text=json.dumps(value,ensure_ascii=False)
        if any(key and key in text for key in keys) or re.search(r'nvapi-[A-Za-z0-9_-]{16,}|Bearer\s+[A-Za-z0-9_.-]{20,}',text):raise ValueError('Potential credential in publication copy')
        return value
    destination.mkdir(parents=True)
    published=[];sources={};counts=state.summarize(ledger);requests_total=0
    for eid,entry in ledger['cells'].items():
        if not entry['segments']:continue
        folders=[Path(f) for f in entry['segments']];last=folders[-1];run=last.parent.parent;row=rows[eid]
        result=state.load(last/'RESULT_V2.json');execution=result['execution']
        target=destination/'episodes'/eid;target.mkdir(parents=True)
        readable=turn_log.export(folders,run,target/'TURNS.md',dict(eval_id=eid,slot=row['program_slot'],program=row['program_id'],tier=row['tier']))
        text=readable.read_text(encoding='utf-8')
        if execution['infra_error'] is not None or execution['outcome'] is None:
            text=text.replace('**NOT SOLVED**','**INFRASTRUCTURE FAILURE — outcome unavailable**')
        text=sanitized(text)
        readable.write_text(text,encoding='utf-8')
        total=0
        with (target/'REQUESTS.jsonl').open('w',encoding='utf-8',newline='\n') as out:
            for folder in folders:
                for request in turn_log.requests_of(folder):
                    total+=1;stem=request.name[:-len('-request.json')];captured=state.load(request)
                    record=dict(episode_id=eid,request=total,payload=captured['payload'],source_request_sha256=state.sha(request))
                    sources[str(request.relative_to(ROOT)).replace('\\','/')]=state.sha(request)
                    for suffix in ('response','error','stream'):
                        path=request.with_name(stem+'-'+suffix+'.json')
                        if path.exists():
                            value=state.load(path)
                            # No transport headers. Response body and captured SSE
                            # chunks are explicit user-authorized transcript copies.
                            record[suffix]=value.get('body',value) if suffix=='response' else value
                            sources[str(path.relative_to(ROOT)).replace('\\','/')]=state.sha(path)
                    out.write(json.dumps(sanitized(record),ensure_ascii=True)+'\n')
        requests_total+=total
        published.append(dict(episode_id=eid,status=entry['status'],outcome=entry['outcome'],turns=execution['steps'],requests=total,
            tokens_in=execution['tokens_in'],tokens_out=execution['tokens_out'],wall_s=execution['wall_s'],
            result_sha256=state.sha(last/'RESULT_V2.json'),recovery=entry.get('recovery'),requires_amended_analysis=bool(entry.get('recovery'))))
    records=[]
    for eid,entry in ledger['cells'].items():
        row=rows[eid];records.append(dict(episode_id=eid,milestone=row['milestone'],tier=row['tier'],program=row['program_id'],model=row['model_code'],condition=row['condition_code'],status=entry['status'],outcome=entry['outcome'],turns=entry.get('turns'),requires_amended_analysis=bool(entry.get('recovery'))))
    with (destination/'EPISODES.csv').open('w',encoding='utf-8',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
    state.save(destination/'PROGRESS.json',sanitized(state.export_snapshot(ledger,list(rows.values()),ledger['binding']['assignment_sha256'])))
    # Shared records refer to a plan by hash, never copy its local checkpoint again.
    for item in published:
        if item.get('recovery'):item['recovery']={k:v for k,v in item['recovery'].items() if k!='path'}
    state.save(destination/'OUTCOMES.json',sanitized(published))
    files={str(p.relative_to(destination)).replace('\\','/'):state.sha(p) for p in destination.rglob('*') if p.is_file()}
    state.save(destination/'PUBLICATION.json',dict(at=state.now(),worker=worker,counts=counts,requests=requests_total,
        authorization='User explicitly requested publication of per-turn prompts/responses and shared progress on 2026-12-14.',
        original_evidence='Original requests, responses, partial streams, checkpoints and VM states remain private, byte-unchanged on originating host. Published files are credential-checked derivatives; headers omitted.',
        source_ledger_sha256=state.sha(ledger_path),source_sha256=sources,publication_sha256=files,
        coverage='Only evidence available on immad; no live peer evidence searched or inferred. Completed baselines and other workers are not recounted here.'))
    if ledger_path.read_bytes()!=before:raise ValueError('Ledger changed during export; publication requires review')
    print(json.dumps(dict(destination=str(destination),counts=counts,requests=requests_total,published_episodes=len(published)),indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--worker',choices=state.HOSTS,required=True);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();export(args.worker,args.out)
