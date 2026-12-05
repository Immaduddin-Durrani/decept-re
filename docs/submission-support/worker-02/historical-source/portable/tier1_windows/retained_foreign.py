"""Reviewed Hamza-only retention during135-ID adoption. Never launches work."""
import hashlib,json
from pathlib import Path
from .common import ROOT,HERE,Context,load,sha,code_sha,member
from .team_allocation import validate_assignment,require_activation,HOME
FOREIGN={'c4992830844b2c69':'completed','9ae44f31859447df':'completed','64af6550da8f3e21':'completed','8db41d07616257fe':'paused'}
VERSION='hamza135-retain-worker03-v1'
DEFAULT=ROOT/'data/team-allocation-local/reviewed-retention-v1/PLAN.json'


def validate_state(assignment,current,plan,*,before_adoption=False):
    if assignment['worker']!='worker-02' or len(assignment['owned_episode_ids'])!=135 or len(set(assignment['owned_episode_ids']))!=135:raise ValueError('Exact Hamza135 allocation required')
    if plan['version']!=VERSION or plan['assignment_sha256']!=assignment['assignment_sha256']:raise ValueError('Reviewed retention assignment differs')
    if current['assignment_sha256']!=(assignment['previous_assignment_sha256'] if before_adoption else assignment['assignment_sha256']):raise ValueError('Ledger assignment binding differs')
    if current['config_hash']!=assignment['config_hash'] or plan['foreign_statuses']!=FOREIGN:raise ValueError('Study or approved foreign set differs')
    owned=set(assignment['owned_episode_ids']);outside={e:v['status'] for e,v in current['cells'].items() if e not in owned and v['status']!='pending'}
    if outside!=FOREIGN:raise ValueError('Only the four explicitly reviewed foreign records may remain')
    if any(v['status']=='claimed' for v in current['cells'].values()):raise ValueError('Active or unsettled claim prevents adoption/window startup')
    for e,v in plan['foreign_ledger_entries'].items():
        if current['cells'].get(e)!=v:raise ValueError('Protected foreign state changed')
    if set(plan['foreign_ledger_entries'])!=set(FOREIGN):raise ValueError('Protected entry set differs')
    for e,v in plan['completed_ledger_entries'].items():
        if current['cells'].get(e)!=v:raise ValueError('Original completed entry changed')
    if len(plan['completed_ledger_entries'])!=86:raise ValueError('Expected86 immutable completions')
    if before_adoption and hashlib.sha256(json.dumps(current,sort_keys=True,separators=(',',':')).encode()).hexdigest()!=plan['ledger_canonical_sha256']:raise ValueError('Ledger changed before adoption')
    return True


def verify(path,assignment,current,*,before_adoption=False):
    path=Path(path).resolve()
    if not path.is_relative_to((ROOT/'data/team-allocation-local').resolve()) or sha(path)!=path.with_suffix('.sha256').read_text().strip():raise ValueError('Retention seal/location changed')
    p=load(path);validate_assignment(assignment);require_activation(assignment);validate_state(assignment,current,p,before_adoption=before_adoption)
    if p['code_sha256']!=load(HERE/'SOURCE_AMENDMENT.json')['code_sha256']:raise ValueError('Reviewed source binding changed')
    for n,h in p['code_sha256'].items():
        if code_sha(member(ROOT,n))!=h:raise ValueError('Reviewed retention code changed:'+n)
    for n,h in p['evidence_sha256'].items():
        if sha(member(ROOT,n))!=h:raise ValueError('Protected evidence changed:'+n)
    for worker in ('worker-01','worker-02','worker-03'):
        if sha(HOME/(worker+'.json'))!=p['registered_assignment_file_sha256'][worker]:raise ValueError('Registered ownership changed')
    return p


def require_retained(assignment,current):
    marker=load(ROOT/'data/team-allocation-local/ADOPTED.json')
    outside={e:v['status'] for e,v in current['cells'].items() if e not in set(assignment['owned_episode_ids']) and v['status']!='pending'}
    if outside and not marker.get('reviewed_foreign_retention'):raise ValueError('Foreign evidence requires its sealed reviewed retention')
    if marker.get('reviewed_foreign_retention'):
        path=Path(marker['reviewed_foreign_retention'])
        if sha(path)!=marker['reviewed_foreign_retention_sha256']:raise ValueError('Adoption retention identity changed')
        verify(path,assignment,current)


def prepare(assignment_path,validation_path):
    assignment=validate_assignment(load(assignment_path));require_activation(assignment);context=Context.installed();context.verify();current=load(context.output/'CAMPAIGN_LEDGER.json');validation=load(validation_path)
    if not validation.get('passed') or validation['code_sha256']!=load(HERE/'SOURCE_AMENDMENT.json')['code_sha256']:raise ValueError('Passing final-code offline validation required')
    if DEFAULT.exists():return verify(DEFAULT,assignment,current,before_adoption=True)
    completed={e:v for e,v in current['cells'].items() if v['status']=='completed'};p=dict(version=VERSION,assignment_sha256=assignment['assignment_sha256'],foreign_statuses=FOREIGN,foreign_ledger_entries={e:current['cells'][e] for e in FOREIGN},completed_ledger_entries=completed,ledger_canonical_sha256=hashlib.sha256(json.dumps(current,sort_keys=True,separators=(',',':')).encode()).hexdigest(),authorization='User explicitly approved leave3completed+1paused worker03-owned evidence on Hamza and dispatch only worker02 registered135IDs',dispatch_foreign=False,change_ownership=False,reset_statuses=False,code_sha256=load(HERE/'SOURCE_AMENDMENT.json')['code_sha256'],registered_assignment_file_sha256={w:sha(HOME/(w+'.json')) for w in ('worker-01','worker-02','worker-03')})
    validate_state(assignment,current,p,before_adoption=True)
    owner={e:a['worker'] for w in ('worker-01','worker-02','worker-03') for a in [load(HOME/(w+'.json'))] for e in a['owned_episode_ids']}
    if any(owner[e]!='worker-03' for e in FOREIGN):raise ValueError('Foreign records must remain worker03-owned')
    files=[Path(v['run_folder'])/'episodes'/e/'RESULT_V2.json' for e,v in completed.items()]
    for e in FOREIGN:
        row=current['cells'][e];folder=Path(row['run_folder'])/'episodes'/e;files += [f for f in folder.rglob('*') if f.is_file()]
        run=Path(row['run_folder']);files += [run/n for n in ('HOST_BINDING.json','AUTHORIZATION.json','API_LEDGER.json','FINAL_CLEANUP.json','SUMMARY.json')]
    receipt=Path(current['cells']['8db41d07616257fe']['pause_receipt']);bundle=load(receipt)
    if sha(receipt)!=current['cells']['8db41d07616257fe']['pause_receipt_sha256'] or bundle['checkpoint']['step_index']!=0 or bundle['prior_wall_s']!=29.235000000000582:raise ValueError('Paused state differs')
    for n,h in bundle['files'].items():
        if sha(receipt.parent/n)!=h:raise ValueError('Paused snapshot differs')
    DEFAULT.parent.mkdir(parents=True,exist_ok=False)
    for source,name in [(context.output/'CAMPAIGN_LEDGER.json','LEDGER_BEFORE.json'),(context.output/'EPISODE_INDEX.jsonl','INDEX_BEFORE.jsonl'),(Path(validation_path),'OFFLINE_VALIDATION.json')]:
        target=DEFAULT.parent/name;target.write_bytes(source.read_bytes());files.append(target)
    p['evidence_sha256']={f.relative_to(ROOT).as_posix():sha(f) for f in sorted(set(files))};DEFAULT.write_text(json.dumps(p,indent=2,sort_keys=True)+'\n');DEFAULT.with_suffix('.sha256').write_text(sha(DEFAULT)+'\n')
    return verify(DEFAULT,assignment,current,before_adoption=True)
