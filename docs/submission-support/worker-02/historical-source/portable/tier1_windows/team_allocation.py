"""Versioned three-worker allocation. Pure planning;no model or VM calls."""
import hashlib,json
from collections import Counter,defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ALLOCATION_ID='team-50-15-35-v1'
HOME=Path(__file__).with_name('allocations')/ALLOCATION_ID
WORKERS={'worker-01':('Immad',450),'worker-02':('Hamza',135),'worker-03':('5080 runner',315)}
TARGET_UNITS={'worker-01':50,'worker-02':15,'worker-03':35}
TIERS=('easy','medium','hard')
def load(p):return json.loads(Path(p).read_bytes())
def identity(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('x',encoding='utf-8') as f:json.dump(v,f,indent=2)

def plan(manifest,programs,schedule,originals,states,extra_protected=None):
 byid={r['episode_id']:r for r in manifest};tiers={p['program_id']:p['tier'] for p in programs}
 if len(byid)!=900 or len(tiers)!=30:raise ValueError('Expected frozen900cells/30programs')
 units=defaultdict(list)
 for r in manifest:units[(r['program_id'],r['variant'])].append(r['episode_id'])
 if len(units)!=300 or any(len(ids)!=3 or len({byid[e]['model_id'] for e in ids})!=3 for ids in units.values()):raise ValueError('Expected three-model program-condition units')
 rank={pid:i for i,pid in enumerate(schedule['program_order'])}
 prior_order=sorted(originals['worker-01']['owned_episode_ids'],key=lambda e:rank[byid[e]['program_id']])
 # Stable sort preserves canonical manifest order inside each program.
 prior_order=sorted([r['episode_id'] for r in manifest if r['episode_id'] in set(prior_order)],key=lambda e:rank[byid[e]['program_id']])
 protected={'worker-01':set(prior_order[:150]),'worker-02':set(originals['worker-02']['episode_ids'][:30]),'worker-03':set()}
 for worker,report in states.items():
  old_owned=set(originals[worker]['owned_episode_ids'])
  for eid,status in report.items():
   if status!='pending' and eid in old_owned:protected[worker].add(eid)
 for worker,ids in (extra_protected or {}).items():protected[worker].update(ids)
 owners={};counts={w:Counter() for w in WORKERS}
 for worker,ids in protected.items():
  for eid in ids:
   if eid not in byid:raise ValueError('Unknown protected ID')
   key=(byid[eid]['program_id'],byid[eid]['variant'])
   if key in owners and owners[key]!=worker:raise ValueError('Conflicting protected ownership')
   if key not in owners:owners[key]=worker;counts[worker][tiers[key[0]]]+=1
 if any(counts[w][t]>TARGET_UNITS[w] for w in WORKERS for t in TIERS):raise ValueError('Protected work exceeds exact balanced quotas;review needed')
 for pid in schedule['program_order']:
  tier=tiers[pid];keys=sorted(k for k in units if k[0]==pid and k not in owners)
  related={owners[k] for k in units if k[0]==pid and k in owners}
  fits=[w for w in WORKERS if TARGET_UNITS[w]-counts[w][tier]>=len(keys)]
  if keys and fits:
   worker=min(fits,key=lambda w:(w not in related,counts[w][tier]/TARGET_UNITS[w],w))
   for key in keys:owners[key]=worker;counts[worker][tier]+=1
  else:
   for key in keys:
    candidates=[w for w in WORKERS if counts[w][tier]<TARGET_UNITS[w]]
    worker=min(candidates,key=lambda w:(w not in related,counts[w][tier]/TARGET_UNITS[w],w))
    owners[key]=worker;counts[worker][tier]+=1
 result=[]
 for worker,(name,total) in WORKERS.items():
  owned=[r['episode_id'] for r in manifest if owners[(r['program_id'],r['variant'])]==worker]
  order=[];seen=set();prefix=originals['worker-02']['episode_ids'][:30] if worker=='worker-02' else []
  for eid in prefix:
   if eid in owned:order.append(eid);seen.add(eid)
  previous=set()
  for milestone in schedule['milestones']:
   increment=set(milestone['program_ids'])-previous;previous.update(increment)
   queues={t:[p for p in schedule['program_order'] if p in increment and tiers[p]==t and any(byid[e]['program_id']==p and e not in seen for e in owned)] for t in TIERS}
   while any(queues.values()):
    for tier in TIERS:
     if not queues[tier]:continue
     pid=queues[tier].pop(0)
     for eid in owned:
      if byid[eid]['program_id']==pid and eid not in seen:order.append(eid);seen.add(eid)
  row=dict(version='tier1-windows-assignment-v1',allocation_id=ALLOCATION_ID,worker=worker,owner=name,config_hash=manifest[0]['config_hash'],episode_ids=order,owned_episode_ids=owned,total_owned=total,program_ids=sorted({byid[e]['program_id'] for e in owned}),tier_episode_counts=dict(Counter(tiers[byid[e]['program_id']] for e in owned)),model_episode_counts=dict(Counter(byid[e]['model_id'] for e in owned)),protected_episode_ids=sorted(protected[worker]),previous_assignment_sha256=originals.get(worker,{}).get('assignment_sha256'),note='Completed work counts toward ownership and is skipped by local ledger;partial work retained. Three models stay together per program-condition. Fixed nested milestones,per-worker E/M/H program-block rotation.')
  row['assignment_sha256']=identity(row)
  if len(owned)!=total or set(order)!=set(owned) or any(counts[worker][t]!=TARGET_UNITS[worker] for t in TIERS):raise ValueError('Allocation quota/order mismatch')
  result.append(row)
 flat=[e for r in result for e in r['owned_episode_ids']]
 if len(flat)!=len(set(flat)) or set(flat)!=set(byid):raise ValueError('Ownership overlap/missing cells')
 return result,dict(first150_immad=prior_order[:150],hamza_original_first30=originals['worker-02']['episode_ids'][:30],shared_programs={p:sorted({owners[k] for k in units if k[0]==p}) for p in tiers if len({owners[k] for k in units if k[0]==p})>1},milestones=schedule['milestones'])

def validate_assignment(value,manifest=None):
 worker=value['worker']
 if value.get('allocation_id')=='team-host-local-tail-402-176-322-v3':
  from .hamza176 import registered_assignment
  registered=registered_assignment(worker)
 elif value.get('allocation_id')=='team-equal-tail-290-135-245-v2':
  from .hamza211 import registered_assignment
  registered=registered_assignment(worker)
 else:registered=load(HOME/(worker+'.json'))
 if value!=registered or identity({k:v for k,v in value.items() if k!='assignment_sha256'})!=value['assignment_sha256']:raise ValueError('Unregistered or changed allocation')
 if manifest is not None:
  known={r['episode_id'] for r in manifest}
  if not set(value['owned_episode_ids'])<=known or value['config_hash']!=manifest[0]['config_hash']:raise ValueError('Study identity changed')
 return value

def require_activation(assignment):
 validate_assignment(assignment)
 if assignment.get('allocation_id')=='team-host-local-tail-402-176-322-v3':
  from .hamza176 import require_local_activation
  return require_local_activation(assignment)
 if assignment.get('allocation_id')=='team-equal-tail-290-135-245-v2':
  from .hamza211 import require_local_activation
  return require_local_activation(assignment)
 active=load(HOME/'ACTIVATION.json')
 if active['allocation_id']!=ALLOCATION_ID or active['assignments'].get(assignment['worker'])!=assignment['assignment_sha256']:raise ValueError('Allocation not activated')
 return active

def guard_retired(assignment):
 retired=ROOT/'data/team-allocation-local/hamza176-v3/DONOR_RETIREMENT.json'
 if retired.exists():
  if assignment.get('allocation_id')!='team-host-local-tail-402-176-322-v3':
   raise ValueError('Hamza old211/135/360dispatch retired;use reviewed adopted176v3 launcher')
  require_activation(assignment)
  return
 if assignment.get('allocation_id')=='team-equal-tail-290-135-245-v2':
  require_activation(assignment)
  return
 if (HOME/'ACTIVATION.json').exists() and assignment.get('allocation_id')!=ALLOCATION_ID:
  raise ValueError('Legacy540/360ownership retired;adopt the activated team assignment before another window')

def guard_original(assignment):
 guard_retired(assignment)
 marker=ROOT/'data/team-allocation-local/ADOPTED.json'
 if marker.exists() and load(marker)['assignment_sha256']!=assignment['assignment_sha256']:raise ValueError('Old ownership retired on this PC;use adopted assignment')
 if assignment.get('allocation_id')==ALLOCATION_ID:
  require_activation(assignment)
  if assignment['worker']!='worker-01' or assignment['total_owned']!=450:raise ValueError('OriginalPC assignment must be Immad450')
  return True
 return False
