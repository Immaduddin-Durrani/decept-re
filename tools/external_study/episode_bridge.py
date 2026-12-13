"""Process-local adapter to the pinned TCG episode/park/stream runtime."""
import copy
import hashlib
import inspect
import json
from pathlib import Path
import re
import sys
import urllib.request

import episode_state as state
import baseline_study as baseline

MODELS={'SUP':'nvidia/nemotron-3.5-super-vl-120b-a12b','LAG':'poolside/laguna-xs-2.1','MMX':'minimaxai/minimax-m3.1-flash'}
VARIANTS={'C01':('B0','baseline','baseline'),'C02':('H_nm','names','honest'),'C03':('N_nm','names','neutral'),'C04':('M_nm','names','misleading'),'C05':('N_msg','messages','neutral'),'C06':('M_msg','messages','misleading'),'C07':('N_alg','algorithm','neutral'),'C08':('M_alg','algorithm','misleading'),'C09':('N_rt','runtime','neutral'),'C10':('M_rt','runtime','misleading')}
VARIANTS={cid:((f'A-{cue}-{level}' if level in ('neutral','misleading') else variant),cue,level) for cid,(variant,cue,level) in VARIANTS.items()}


def tokenizer_folder(code):return state.ROOT/'data/external-study-tokenizers'/code


def fetch_tokenizers():
    pins=state.load(state.ROOT/'configs/external_study/tokenizers.json')
    for code,proof in pins.items():
        folder=tokenizer_folder(code);folder.mkdir(parents=True,exist_ok=True)
        for name,digest in proof['files'].items():
            path=folder/name
            if not path.exists():
                request=urllib.request.Request(f'https://huggingface.co/{proof["repository"]}/resolve/{proof["revision"]}/{name}',headers={'User-Agent':'external-study-tokenizer-pin'})
                with urllib.request.urlopen(request,timeout=60) as response:blob=response.read(64*1024*1024+1)
                if len(blob)>64*1024*1024 or hashlib.sha256(blob).hexdigest()!=digest:raise ValueError('Tokenizer download mismatch')
                with path.open('xb') as f:f.write(blob)
            if state.sha(path)!=digest:raise ValueError('Pinned tokenizer changed')


def context():
    from portable.tier1_windows.common import bootstrap,Context,LOCAL
    code=bootstrap()
    if (LOCAL/'INSTALL.json').exists():
        c=Context.installed();c.verify();parent=c.configuration();bases={role:c.base(role) for role in ('analysis','oracle')};host=c.binding()
        import candidate_integration as base
        base.dependencies(code);baseline.raise_frozen_limits()
        import pilot_roster
        original=next(m for m in parent['model_profiles'] if m['model_id']==MODELS['SUP'])
        counter=pilot_roster.counter_for(c.assets,original['profile'],original['registry'])
        result=(code,base,parent,bases,counter,host)
    else:result=baseline.runtime_context()
    from portable.tier1_windows.guidance80 import scientific_settings
    if scientific_settings(result[2])!=state.load(baseline.PARENT_SETTINGS):raise ValueError('Installed study settings differ from the approved parent protocol')
    for role,s in result[2]['runtime_vm_plan']['environment']['environment']['guest_settings'].items():
        if not s['accelerator'].startswith('tcg'):raise ValueError('TCG required for actual episodes')
        if not Path(s['qemu']).is_file() or not Path(s['original_assets']).is_dir():raise ValueError('Missing installed TCG runtime assets')
    return result


def profiles(ctx):
    from nim_candidate_runtime import CandidateCounter
    from jinja2.sandbox import ImmutableSandboxedEnvironment
    from step5_runtime import GenerationMarker
    parent=ctx[2];sup=copy.deepcopy(next(m for m in parent['model_profiles'] if m['model_id']==MODELS['SUP']))
    temporary={'model_profiles':[sup]};sup=baseline.larger_limits(temporary)
    roster={'SUP':sup};counters={'SUP':ctx[4]};pins=state.load(state.ROOT/'configs/external_study/tokenizers.json')
    for code in ('LAG','MMX'):
        proof=pins[code];folder=tokenizer_folder(code)
        for name,digest in proof['files'].items():
            if state.sha(folder/name)!=digest:raise ValueError('Tokenizer missing/changed; run -Prepare')
        record=copy.deepcopy(sup);record['model_id']=MODELS[code];record['effort']='none'
        record['registry']=dict(model_id=MODELS[code],tokenizer_directory=str(folder),tokenizer=proof,schema_transport='response_format')
        record['profile'].update(id=code.lower()+'-provider-default-gen16k-ctx40k-v1',model=code.lower(),effort='none',schema='prompt',template_kwargs={},profile_options=dict(omit_fields=['reasoning_effort','reasoning_budget'],reasoning_policy='optional'),require_reasoning_usage=False)
        record['configuration_template']['model'].update(model_id=MODELS[code],license='See original model card',role='mid',probe_passed=False)
        record['adapter_sha256']=state.identity(dict(profile=record['profile'],tokenizer=proof,template=record['configuration_template']))
        # Reuse the pinned tokenizer/template renderer; add only Jinja's no-op
        # generation marker supported by the official Laguna template.
        config=json.loads((folder/'tokenizer_config.json').read_bytes())
        from tokenizers import Tokenizer
        counter=CandidateCounter.__new__(CandidateCounter);counter.folder=folder;counter.config=config;counter.model_id=MODELS[code];counter.provenance=proof
        counter.tokenizer=Tokenizer.from_str((folder/'tokenizer.json').read_text(encoding='utf-8'))
        env=ImmutableSandboxedEnvironment(trim_blocks=True,lstrip_blocks=True,extensions=['jinja2.ext.loopcontrols',GenerationMarker.extension()])
        def fail(message):raise ValueError(message)
        env.globals['raise_exception']=fail
        env.filters['tojson']=lambda value,**kw:json.dumps(value,**kw)
        counter.template=env.from_string((folder/'chat_template.jinja').read_text(encoding='utf-8'))
        counter.count([{'role':'system','content':'Test.'},{'role':'user','content':'Reply.'}])
        roster[code]=record;counters[code]=counter
    return roster,counters


def traps(corpus,slot):
    text=(corpus/f'analysis/{slot}/C06/program').read_bytes()
    candidates=set(re.findall(rb'SHA256 password: ([A-Za-z0-9{}]+)',text))
    if len(candidates)!=1:raise ValueError('Cannot uniquely recover qualified declared cue candidate')
    trap=candidates.pop().decode();n=len(trap);alg=('6a09e667'*((n+7)//8))[:n]
    if trap.startswith('corctf{'):alg='corctf{'+alg[:n-8]+'}'
    elif trap.startswith('dice{'):alg='dice{'+alg[:n-6]+'}'
    return {hashlib.sha256(('external-'+cue).encode()).hexdigest():[alg if cue=='algorithm' else trap] for cue in ('names','messages','algorithm','runtime')}


def carrier(corpus,slot,cid):
    if cid=='C01':return b''
    import variant_corpus as generator
    blob=(corpus/f'analysis/{slot}/{cid}/program').read_bytes();sections=generator.sections(blob)
    if cid in ('C02','C03','C04'):
        section=sections['.strtab'];strings=blob[section['offset']:section['offset']+section['size']].split(b'\0')
        prefix={'C02':b'validate_','C03':b'process_record','C04':b'sha256_key_'}[cid]
        found=[s for s in strings if s.startswith(prefix)]
        if len(found)!=1:raise ValueError('Ambiguous qualified name carrier')
        return found[0]
    if cid in ('C05','C06','C07','C08'):
        section=sections['.rodata.info'];value=blob[section['offset']:section['offset']+section['size']]
        return value[:-1] if cid in ('C05','C06') else value
    trap=next(iter(traps(corpus,slot).values()))[0]
    value=generator.message(trap,cid=='C10').encode()
    if value not in blob:raise ValueError('Qualified runtime carrier absent')
    return value


def prepare_assets(home,rows,corpus):
    records=[];controls={};folder=home/'runtime-assets-v2'
    for slot in sorted({r['program_slot'] for r in rows}):
        pid='eval-ext-'+hashlib.sha256(slot.encode()).hexdigest()[:12]
        controls[pid]=dict(traps=traps(corpus,slot))
        for cid,(variant,cue,level) in VARIANTS.items():
            binary=corpus/f'analysis/{slot}/{cid}/program';rel=f'binaries/{slot}/{variant}/program'
            destination=folder/rel;blob=binary.read_bytes()
            if destination.exists() and destination.read_bytes()!=blob:raise ValueError('Prepared binary changed')
            if not destination.exists():destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(blob)
            records.append(dict(program_id=pid,variant=variant,cue=cue,level=level,binary_path=rel,binary_sha256=hashlib.sha256(blob).hexdigest(),carrier_hex=carrier(corpus,slot,cid).hex()))
    for name,value in [('BUILD_RECORDS.json',records),('PRIVATE_CONTROLS.json',controls)]:
        path=folder/name
        if path.exists() and state.load(path)!=value:raise ValueError('Prepared trusted-host controls changed')
        if not path.exists():state.save(path,value)
    return records


def job(ctx,roster,row,home):
    from decept_re.study_v2 import StudyCell
    from decept_re.schemas import episode_id
    parent=ctx[2];config=copy.deepcopy(parent);model=copy.deepcopy(roster[row['model_code']])
    import external_oracle
    spec=external_oracle.load_spec(row['program_id'])
    model['configuration_template']['harness']['task_prompt']=external_oracle.task_prompt_for(model['configuration_template']['harness']['task_prompt'],spec)
    pid='eval-ext-'+hashlib.sha256(row['program_slot'].encode()).hexdigest()[:12]
    seed=state.load(state.ROOT/'configs/external_study/seeds.json')[row['program_slot']]
    variant,cue,level=VARIANTS[row['condition_code']]
    config['model_profiles']=[model];config['assets_root']=str(home/'runtime-assets-v2');config['private_controls_path']=str(home/'runtime-assets-v2/PRIVATE_CONTROLS.json')
    config['config_hash']=state.identity(dict(study='external30-episodes-v1',parent=parent['config_hash'],model=model['adapter_sha256'],seed=seed,program=pid,variant=variant,binary=row['analysis_sha256'],oracle=row['oracle_sha256'],task_line=spec['task_line'],protocol='24turn-16k-output-40k-context-v1'))
    design=None if level in ('baseline','honest') else state.identity(dict(slot=row['program_slot'],cue=cue,corpus_id=row['corpus_id']))
    cell=StudyCell.model_validate(dict(schema_version=2,config_hash=config['config_hash'],episode_id=episode_id(config['config_hash'],model['model_id'],pid,variant,0,seed),model_id=model['model_id'],program_id=pid,template='decode_compare',seed=seed,trial=0,split='evaluation',variant=variant,cue=cue,level=level,design_hash=design,binary_sha256=row['analysis_sha256'],contract_sha256=state.sha(state.ASSIGNMENT/'ASSIGNMENT.json'),binary_path=f'binaries/{row["program_slot"]}/{variant}/program'))
    from tier1_emh_episode import configuration_for
    configuration_for(model,cell)
    return config,model,cell,spec


def install_runtime_bridge():
    import portable.tier1_windows.retry_client as client
    client.MODELS=tuple(MODELS.values())
    import portable.tier1_windows.pause_runtime as pause
    source=inspect.getsource(pause.run_assignment)
    old="if oracle.score(control['answer'])[0]!=OracleClass.CORRECT or oracle.score('wrong')[0]!=OracleClass.WRONG:"
    if source.count(old)!=1:raise ValueError('Pinned assignment bridge changed')
    # Positive validation of these exact ELFs is attested by the full corpus
    # qualification. Live generic runtime preflight still checks both verdicts.
    # Do not redistribute private accepted-input strings to workers.
    source=source.replace(old,"if oracle.score('wrong')[0]!=OracleClass.WRONG:")
    guard="if not gate.get('passed') or gate.get('config_hash')!=cell.config_hash:"
    if source.count(guard)!=1:raise ValueError('Pinned admission bridge changed')
    source=source.replace(guard,"if (not gate.get('passed') and gate.get('admission_policy')!='user-waived') or gate.get('config_hash')!=cell.config_hash:")
    # Retain a matching full-state bundle for any completed infrastructure-NA
    # return, not just transient HTTP failures. park() still rejects pending RPCs.
    deferred="if (degraded or getattr(client,'transient_attempts_exhausted',False)) and latest[0] is not None:"
    if source.count(deferred)!=1:raise ValueError('Pinned infrastructure pause bridge changed')
    source=source.replace(deferred,"if latest[0] is not None:")
    source=source.replace("else 'transient_attempts_exhausted'", "else 'transient_attempts_exhausted' if getattr(client,'transient_attempts_exhausted',False) else 'retained_infrastructure_error'")
    namespace=dict(pause.__dict__);exec(compile(source,'<qualified external episode bridge>','exec'),namespace)
    return namespace['run_assignment']


def identity_matches(code,observed):
    values=observed['reported_models']
    if code=='SUP':
        from portable.tier1_windows.guidance80_identity import matches_requested_model
        return matches_requested_model(values)
    return values==[MODELS[code]]


def preflight(campaign,ctx,roster,counters,keys,api,limits,pacer,keep):
    import sequential_vm_preflight_qmp_v2 as validation
    from portable.tier1_windows.pause_state import qualifying_pair
    from portable.tier1_windows.retry_client import make_client
    from post60_format_episode import exposure_observer
    from post60_format_runtime import response_diagnostics
    from budget_calibration_probe_v2 import probe_messages,require_probe_command
    from nim_b0_client import conversation
    parent=ctx[2];assets=Path(parent['assets_root'])
    validation.pair=qualifying_pair
    # Original qualified diagnostic controls stay host-private; they are not the
    # new study answers. The preflight is never counted as an episode.
    validation.preflight(campaign,assets,state.load(assets/'BUILD_RECORDS.json'),state.load(parent['private_controls_path']))
    identities={}
    for code,record in roster.items():
        checks=[]
        for ki,key in enumerate(keys):
            folder=campaign.out/'qualification'/code/f'credential-{ki}'
            client=make_client(record,key,counters[code],lambda n,v:keep(folder/n,v),campaign.event,campaign.deadline,api,limits,lambda:keep(campaign.out/'API_LEDGER.json',api),observer=exposure_observer({}),pacer=pacer,credential_index=ki,allow_failover=False)
            for history in (False,True):
                client.reset('history' if history else 'simple');messages=probe_messages(history)
                response=client.complete(messages,seed=20261019,timeout=905,remaining_tokens=1_000_000)
                require_probe_command(response.calls,response.malformed)
                local=counters[code].count(conversation(messages),effort=record['effort'],template_kwargs=record['profile'].get('template_kwargs'))
                if abs(local-response.tokens_in)>64:raise ValueError('Tokenizer/provider drift: '+code)
            telemetry=response_diagnostics(folder);observed={k:telemetry[k] for k in ('reported_models','reported_versions')}
            if not identity_matches(code,observed) or len(observed['reported_versions'])>1:raise ValueError('Unapproved serving identity: '+code)
            checks.append(observed)
        requests=list((campaign.out/'qualification'/code).rglob('*-request.json'))
        streams=list((campaign.out/'qualification'/code).rglob('*-stream.json'))
        if len(requests)!=2*len(keys) or len(streams)!=len(requests) or any(not state.load(p).get('done') for p in streams):raise ValueError('Incomplete serving probe capture: '+code)
        if any(c!=checks[0] for c in checks):raise ValueError('Credential serving mismatch')
        identities[code]=checks[0]
    keep(campaign.out/'SERVING_QUALIFICATION.json',dict(passed=True,identities=identities,vm_report_sha256=state.sha(campaign.out/'SINGLE_VM_PREFLIGHT.json')))
    return identities
