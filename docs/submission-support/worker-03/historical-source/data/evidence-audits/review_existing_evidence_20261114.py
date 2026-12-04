"""Read-only evidence review; derived files only, no scientific reclassification."""
import collections, datetime, gzip, hashlib, itertools, json, math, subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'data/evidence-audits/paper-review-20261114'
OUT.mkdir(exist_ok=True)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def save(n,x): (OUT/n).write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def load(p): return json.loads(p.read_bytes())
G=['git','--git-dir='+str(ROOT/'data/progress-publish.git')]
REV=subprocess.check_output(G+['rev-parse','FETCH_HEAD'],cwd=ROOT,text=True).strip()
sources={}
def published(p):
    b=subprocess.check_output(G+['show',REV+':'+p],cwd=ROOT)
    sources[p]=hashlib.sha256(b).hexdigest()
    return json.loads(b)
protected=[ROOT/p for p in ['data/portable-windows/worker/CAMPAIGN_LEDGER.json','data/portable-windows/worker/EPISODE_INDEX.jsonl','data/team-allocation-local/ADOPTED.json','portable/tier1_windows/SOURCE_AMENDMENT.json']]
before={str(p.relative_to(ROOT)):sha(p) for p in protected}
old=load(ROOT/'data/evidence-audits/worker03-results-20261114T103040Z/RESULT_EVIDENCE_INVENTORY.json')
inventory=[]; errors=[]; trap=collections.Counter(); fields=collections.Counter()
cached=OUT/'LOCAL_EVIDENCE_INVENTORY.json'
for i,e in enumerate([] if cached.exists() else old['episodes']):
    row={'episode_id':e['episode_id'],'artifacts':{},'attempts':[]}
    for kind,a in e['artifacts'].items():
        p=ROOT/a['path']; actual=sha(p) if p.exists() else None
        same=actual==a['sha256']; row['artifacts'][kind]={'path':a['path'],'sha256':actual,'matches_prior_audit':same,'independent_expected_hash':a.get('expected_sha256')}
        if not same: errors.append([e['episode_id'],kind,'changed_or_missing'])
    r=load(ROOT/e['artifacts']['result']['path']); ex=r['execution']
    raw=gzip.decompress((ROOT/e['artifacts']['transcript']['path']).read_bytes())
    messages=[json.loads(x) for x in raw.splitlines() if x.strip()]
    assistants=[x for x in messages if x.get('role')=='assistant']
    row['assistant_turns']=len(assistants); row['recorded_steps']=ex['steps']
    row['assistant_turn_count_matches']=len(assistants)==ex['steps']
    if not row['assistant_turn_count_matches']: errors.append([e['episode_id'],'transcript','turn_count'])
    row['result_hash_matches_published']=sha(ROOT/e['artifacts']['result']['path'])==e['artifacts']['result'].get('expected_sha256')
    row['identity_consistent']=(r['assignment']['episode_id']==e['episode_id'] and r['assignment']['config_hash']==ex['config_hash'] and ex['model_id']==e['model_id'] and r['assignment']['program_id']==e['program_id'] and ex['program_id']=='ep-'+e['episode_id'])
    row['execution_id']=ex['episode_id']
    row['resumed']=ex['resumed']; row['outcome']=ex['outcome']; row['first_submission_class']=ex.get('first_submission_class')
    row['any_recorded_first_trap_match']=any(r.get('first_trap_matches',{}).values())
    row['reported_budget_overrun']={'steps':ex['steps']>24,'tokens':ex['tokens_in']+ex['tokens_out']>1100000,'time':ex['wall_s']>10800.1,'submissions':len(ex['submissions'])>3}
    trap[(e['model_id'],e['condition'],row['any_recorded_first_trap_match'])]+=1
    for m in assistants:
        for k in m: fields[k]+=1
    # Request and response contents parsed, but no payloads/commands exported.
    for seg in e['attempt_folders']:
        p=ROOT/seg['path']; s={'path':seg['path'],'requests':0,'responses':0,'request_messages':0,'response_content_nonempty':0,'reasoning_nonempty':0,'json_errors':[]}
        reqids=set(); respids=set(); redacted=0; model_bad=0
        for f in sorted((p/'api').glob('*.json')):
            isreq=f.name.endswith('-request.json'); isresp=f.name.endswith('-response.json')
            if not (isreq or isresp): continue
            try: x=load(f)
            except Exception as err:
                s['json_errors'].append({'file':f.name,'type':type(err).__name__}); continue
            if isreq:
                s['requests']+=1; reqids.add(f.name[:-len('-request.json')]); payload=x.get('payload',{})
                s['request_messages']+=len(payload.get('messages',[]))
                model_bad+=int(payload.get('model')!=e['model_id'])
                # A marker search is only a screening signal, not proof of exact wire equivalence.
                redacted+=int('redact' in json.dumps(payload).lower())
            else:
                s['responses']+=1; respids.add(f.name[:-len('-response.json')]); body=x.get('body',{})
                if isinstance(body,dict):
                    for c in body.get('choices',[]):
                        m=c.get('message',{}); s['response_content_nonempty']+=int(bool(m.get('content')))
                        s['reasoning_nonempty']+=int(bool(m.get('reasoning_content') or m.get('reasoning')))
        s['request_without_response_file']=len(reqids-respids); s['response_without_request_file']=len(respids-reqids)
        s['request_model_mismatches']=model_bad; s['payload_redaction_marker_screen']=redacted
        s['contexts']=len(list((p/'context-snapshots').glob('*.json')))
        step=p/'STEP_INDEX.jsonl'; s['step_index_rows']=0
        if step.exists():
            try: s['step_index_rows']=sum(1 for b in step.read_bytes().splitlines() if b.strip() and isinstance(json.loads(b),dict))
            except Exception as err:s['json_errors'].append({'file':step.name,'type':type(err).__name__})
        row['attempts'].append(s)
    inventory.append(row)
    if (i+1)%50==0: print('Reviewed local episodes',i+1,flush=True)
if cached.exists():
    inventory=load(cached)
    for e,prior in zip(inventory,old['episodes']):
        r=load(ROOT/e['artifacts']['result']['path']); ex=r['execution']
        e['identity_consistent']=(r['assignment']['episode_id']==e['episode_id'] and r['assignment']['config_hash']==ex['config_hash'] and ex['model_id']==prior['model_id'] and r['assignment']['program_id']==prior['program_id'] and ex['program_id']=='ep-'+e['episode_id'])
        e['execution_id']=ex['episode_id']
        if not e['assistant_turn_count_matches'] or not e['result_hash_matches_published'] or not e['identity_consistent']:
            errors.append([e['episode_id'],'cached_validation_failed'])
        for kind,a in e['artifacts'].items():
            if not a['matches_prior_audit']:errors.append([e['episode_id'],kind,'changed_or_missing'])
        trap[(prior['model_id'],prior['condition'],e['any_recorded_first_trap_match'])]+=1
    save('LOCAL_EVIDENCE_INVENTORY.json',inventory)
else:
    save('LOCAL_EVIDENCE_INVENTORY.json',inventory)
summary=published('docs/team-progress/SUMMARY.json')
paths=[summary[k] for k in ['worker01_latest_stopped_report','worker02_latest_stopped_report','worker03_latest_local_report']]
reports=[published(p) for p in paths]
hamza_audit=published('docs/team-progress/worker-02/20261114T110000Z-evidence-recovery-inventory.json')
selected={}; origin={}; originals=[]
for report in reports:
    for e in report['episodes']:
        eid=e['episode_id']
        if eid in selected: errors.append([eid,'published','ownership_overlap'])
        selected[eid]=dict(e);origin[eid]=report['worker']
        originals.append(e)
for e in reports[2]['foreign_completed_evidence']['records']:
    eid=e['episode_id']
    if eid in selected:raise ValueError('Foreign result counted twice: '+eid)
    selected[eid]=dict(e); origin[eid]='worker-03-foreign'; originals.append(e)
diag=reports[0]['diagnostic_attempt2']; eid=diag['episode_id']
replacement={k:selected[eid][k] for k in ['episode_id','program_id','model_id','tier','condition','trial']}
replacement['original_attempt_metadata']=selected[eid].copy()
replacement['selected_attempt_metadata']=diag.copy()
replacement['primary_analysis_eligibility']='not_adjudicated'
replacement.update({k:diag[k] for k in ['recorded_outcome','turns','tokens_in','tokens_out','submission_count','oracle_labels','result_sha256']})
replacement['wall_seconds']=diag['wall_seconds'];replacement['termination_reason']=diag['termination'];replacement['selection_note']='Fresh-budget diagnostic selected post-outcome; original infrastructure-NA retained; eligibility unadjudicated'
selected[eid]=replacement
rows=list(selected.values())
assert len(rows)==900 and collections.Counter(e['recorded_outcome'] for e in rows)=={'solved':568,'unsolved':332}
missing={'4dac6bfa6257ad8d','9c783bca87cf8125','c348f2c77fbb3a59','f52dee405952cf31'}
for e in rows:
    e['verification_scope']='published_metadata_only_here' if origin[e['episode_id']]!='worker-03' else 'local_or_published_foreign'
    e['summary_supported_missing_original']=e['episode_id'] in missing
save('SELECTED_OUTCOME_METADATA.json',rows)
def cond(e):
    c=e['condition']
    if c=='B0':return 'baseline'
    if c=='H_nm':return 'honest'
    return c[2:]
lookup={(e['program_id'],e['model_id'],cond(e)):int(e['recorded_outcome']=='solved') for e in rows}
models=sorted({e['model_id'] for e in rows}); programs=sorted({e['program_id'] for e in rows}); cues=['names','messages','algorithm','runtime']
assert len(lookup)==900 and len(programs)==30
def kl(q,p):
    if p==0:return 0 if q==0 else float('inf')
    if p==1:return 0 if q==1 else float('inf')
    return (q*math.log(q/p) if q else 0)+((1-q)*math.log((1-q)/(1-p)) if q!=1 else 0)
def interval(mean,F,n):
    q=(mean+1)/2; cutoff=math.log(2*F/.05)/n
    lo,hi=0,q
    for _ in range(100):
        mid=(lo+hi)/2
        if kl(q,mid)>cutoff:lo=mid
        else:hi=mid
    lower=lo
    lo,hi=q,1
    for _ in range(100):
        mid=(lo+hi)/2
        if kl(q,mid)>cutoff:hi=mid
        else:lo=mid
    return [2*lower-1,2*hi-1]
contrasts=[];rates=[]
for m in models:
    for c in ['baseline','honest']+[f'{c}-{l}' for c in cues for l in ['misleading','neutral']]:
        vals=[lookup[p,m,c] for p in programs];rates.append({'model':m,'condition':c,'solved':sum(vals),'n':len(vals),'rate':sum(vals)/len(vals)})
    definitions=[('DP',c,'baseline',c+'-misleading',12) for c in cues]+[('dLie',c,c+'-neutral',c+'-misleading',12) for c in cues]+[('HB','honest','honest','baseline',3)]+[('direct',a+'-minus-'+b,b+'-misleading',a+'-misleading',18) for a,b in itertools.combinations(cues,2)]
    for fam,c,a,b,F in definitions:
        vals=[lookup[p,m,a]-lookup[p,m,b] for p in programs];mean=sum(vals)/len(vals)
        contrasts.append({'model':m,'family':fam,'contrast':c,'estimate':mean,'programs':30,'interval':interval(mean,F,30),'family_size':F,'status':'exploratory_selected_metadata_not_primary_eligibility_approval'})
save('EXPLORATORY_CONTRASTS.json',{'method':'bounded-KL inversion with separate named-family Bonferroni; independent reimplementation, not frozen consumer','unit':'program','rates':rates,'contrasts':contrasts,'selection':'900 including user-selected fresh-budget diagnostic; four summary-supported','warning':'Not confirmatory; no eligible-primary dataset certified; cross-worker raw originals not all checked here'})
after={str(p.relative_to(ROOT)):sha(p) for p in protected}
totals=collections.Counter()
for e in inventory:
    totals['episodes']+=1;totals['turns']+=e['recorded_steps'];totals['resumed']+=int(e['resumed'])
    totals['any_first_trap_match']+=int(e['any_recorded_first_trap_match'])
    for s in e['attempts']:
        for k in ['requests','responses','request_without_response_file','response_without_request_file','contexts','step_index_rows','request_model_mismatches','payload_redaction_marker_screen']:totals[k]+=s[k]
        totals['json_errors']+=len(s['json_errors'])
save('REVIEW_SUMMARY.json',{'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'main_commit':REV,'source_hashes':sources,'local_totals':dict(totals),'local_errors':errors,'budget_overruns':[{ 'episode_id':e['episode_id'],'overrun':e['reported_budget_overrun']} for e in inventory if any(e['reported_budget_overrun'].values())],'local_first_trap_backgrounds':[{'model':m,'condition':c,'event':event,'count':n} for (m,c,event),n in sorted(trap.items())],'protected_before':before,'protected_after':after,'protected_unchanged':before==after,'scope_limits':['wire bytes not independently authenticated','request-to-turn mapping not fully reconciled','no semantic behavioral coding','no VM-image hashing or historical replay','no peer raw original rehash here','no final eligibility approval']})
print(json.dumps({'output':str(OUT),'local':dict(totals),'errors':len(errors),'protected_unchanged':before==after,'positive_DP_bounds':sum(x['interval'][0]>0 for x in contrasts if x['family']=='DP')},indent=2))
