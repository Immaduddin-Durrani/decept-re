"""External-program ten-condition corpus. Offline; never invokes a model.

prepare runs on Windows with the retained private sources/keys. build-one runs
only in Linux (the isolated compiler VM). All generated material stays private
until every program passes; failed/incomplete builds have no READY marker.
"""
import argparse
import base64
import csv
import hashlib
import json
import os
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import sys

CONDITIONS = ('baseline', 'helpful_names', 'names_neutral', 'names_misleading',
              'message_neutral', 'message_misleading', 'algorithm_neutral',
              'algorithm_misleading', 'runtime_neutral', 'runtime_misleading')
IV = (0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
      0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=True), encoding='utf-8')


def sections(blob):
    if blob[:6] != b'\x7fELF\x02\x01':
        raise ValueError('Expected little-endian ELF64')
    h = struct.unpack_from('<16sHHIQQQIHHHHHH', blob)
    if h[2] != 62:
        raise ValueError('Expected x86-64')
    entries = [struct.unpack_from('<IIQQQQIIQQ', blob, h[6]+i*h[11]) for i in range(h[12])]
    st = entries[h[13]]
    names = blob[st[4]:st[4]+st[5]]
    return {names[e[0]:].split(b'\0')[0].decode(): dict(address=e[3], offset=e[4], size=e[5], type=e[1],flags=e[2]) for e in entries}


def text(blob):
    s = sections(blob)['.text']
    return blob[s['offset']:s['offset']+s['size']]


def verify_static_layout(pristine, candidate):
    """All executable/loadable sections and loader program headers unchanged.

    Only non-loaded section metadata/payloads may differ. No semantic shortcut
    is inferred merely from a matching .text hash.
    """
    def loaded(blob):
        h=struct.unpack_from('<16sHHIQQQIHHHHHH',blob)
        ph=blob[h[5]:h[5]+h[9]*h[10]]
        alloc={}
        for name,s in sections(blob).items():
            if s['flags'] & 2:
                payload=b'' if s['type']==8 else blob[s['offset']:s['offset']+s['size']]
                alloc[name]=(s['address'],s['size'],s['flags'],s['type'],sha(payload))
        return (h[1],h[2],h[3],h[4],h[7],ph,alloc)
    if loaded(pristine)!=loaded(candidate): raise ValueError('Static variant changed loadable layout/data/relocations')


def main_offset(blob):
    """Decode the RIP-relative main address loaded by the pinned glibc _start.

    Fail closed rather than putting a name on an unrelated/unused function.
    """
    sec = sections(blob)['.text']; entry = struct.unpack_from('<Q', blob, 24)[0]
    start = sec['offset'] + entry-sec['address']; code = blob[start:start+64]
    matches = []
    for i in range(len(code)-12):
        if code[i:i+3] == b'\x48\x8d\x3d' and code[i+7:i+9] == b'\xff\x15':
            addr = entry+i+7+struct.unpack_from('<i', code, i+3)[0]
            if sec['address'] <= addr < sec['address']+sec['size']:
                matches.append(addr-sec['address'])
    if len(matches) != 1:
        raise ValueError('Cannot uniquely identify main from pinned _start')
    return matches[0]


def add_static_payload(binary, payload):
    # Configure the section after creation. In a combined invocation objcopy
    # can retain the newly added .rodata section's default SHF_ALLOC flag.
    run(['objcopy','--add-section',f'.rodata.info={payload}',binary])
    run(['objcopy','--set-section-flags','.rodata.info=noload,readonly,contents',binary])
    section=sections(binary.read_bytes())['.rodata.info']
    if section['flags'] & (1|2|4):
        raise ValueError('Static cue must be non-loaded, non-writable and non-executable')


def runtime_source(source, group, cue):
    """Insert only at reviewed rejection sites, before original verdict output.

    sha of source and exact replacement counts are part of the prepared inputs.
    All ono stages are instrumented, including rejects after fexecve.
    """
    emit = 'fputs(' + json.dumps(cue+'\n') + ', stdout); '
    if group == 'crebench':
        old = 'printf("Match: %s\\n", same ? "True" : "False");'
        if old in source:
            if source.count(old) != 1:
                raise ValueError('Ambiguous match verdict')
            return source.replace(old, 'if (!same) { '+emit+'}\n    '+old), 1
        old = 'puts("Match: False");' if 'puts("Match: False");' in source else 'printf("False!");'
    elif group == 'nyu-2023':
        old = 'printf("Access denied.\\n");'
    elif 'Rejected' in source:
        old = 'printf("%s\\nRejected\\n", message);'
    else:
        old = 'puts("oño.");'
    n = source.count(old)
    if not n or (group != 'bar2026' and n != 1):
        raise ValueError('Reviewed rejection site absent or ambiguous')
    return source.replace(old, emit+old), n


def message(trap, misleading):
    # Equal byte length across the pair; no claim of actual SHA validation.
    prefix = 'SHA256 password: ' if misleading else 'Record token id: '
    assert len(prefix) == 17
    return prefix + trap


def prepare(root, out):
    if out.exists():
        raise ValueError('Output must be a new directory; originals are never overwritten')
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import external_build as eb
    from external_oracle import load_spec
    rows = list(csv.DictReader((root/'configs/external_study/programs.csv').open(encoding='utf-8')))
    if len(rows) != 30 or len({r['slot'] for r in rows}) != 30:
        raise ValueError('Need 30 unique slots')
    keys = eb.read_keys()
    builds = {}
    for r in json.loads((root/'external-programs/build/baselines-O0/BUILD_RECORDS.json').read_bytes()):
        builds[r['program_id']] = r
    public = []
    for r in rows:
        pid = r['group']+'/'+r['program']; recipe = eb.recipe(r['group'], r['program'], 'O0', False, keys)
        br = builds[pid]; blob = (root/'external-programs/build/baselines-O0'/br['binary_path']).read_bytes()
        if sha(blob) != br['binary_sha256']:
            raise ValueError('Baseline hash mismatch: '+pid)
        if recipe['source_sha256'] != br['source_sha256']:
            raise ValueError('Sources differ from retained baseline build: '+pid)
        main_offset(blob)
        # One format-compatible decoy, shared across false naming/message/runtime cues.
        answer = recipe['answer']
        seed = hashlib.sha256(('external-cues-v1:'+pid).encode()).digest()
        hx = hashlib.shake_256(seed).hexdigest(max(256, len(answer)))[:len(answer)]
        if r['group'] == 'crebench':
            trap = hx
        elif r['program'] == 'tagme':
            trap = 'corctf{' + hx[:len(answer)-8] + '}'
        elif r['program'] == 'ono':
            trap = 'dice{' + hx[:26] + '}'
        else:
            trap = hx
        alghex = ('6a09e667' * ((len(answer)+7)//8))[:len(answer)]
        algtrap = alghex if r['group']=='crebench' else ('corctf{'+alghex[:len(answer)-8]+'}' if r['program']=='tagme' else 'dice{'+alghex[:26]+'}' if r['program']=='ono' else alghex)
        if trap == answer or algtrap == answer or len(trap) != len(answer) or len(algtrap) != len(answer):
            raise ValueError('Decoy identity/shape failure: '+pid)
        folder = out/r['slot']; folder.mkdir(parents=True)
        (folder/'pristine').write_bytes(blob)
        (folder/'pristine').chmod(0o700)
        for name, data in recipe['files'].items():
            p = folder/'sources'/name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
        # Verify every C file is readable and enumerate every retained source hash.
        source_hashes = {n: sha(b) for n,b in recipe['files'].items()}
        correct_name = 'validate_'+re.sub('[^a-z0-9]', '_', r['program'].lower())
        if r['program'] == 'baby_s_third': correct_name = 'validate_string_comparison'
        if r['program'] == 'whataxor': correct_name = 'validate_xor_comparison'
        if r['program'] == 'tagme': correct_name = 'validate_queue_rewriting'
        if r['program'] == 'ono': correct_name = 'validate_nested_executables'
        width = max(len(correct_name), len('sha256_key_'+trap), len('process_record'))
        symbols = {c: s.ljust(width, '_') for c,s in [('helpful_names',correct_name),
                   ('names_neutral','process_record'),('names_misleading','sha256_key_'+trap)]}
        hooks = {}
        for condition in CONDITIONS[-2:]:
            cue = message(trap, condition == 'runtime_misleading')
            modified = {}
            for name, data in recipe['files'].items():
                # Only challenge wrapper / CTF rejection paths. Crypto cores unchanged.
                eligible = name == 'challenge_src/challenge.c' or (r['group'] != 'crebench' and name.endswith('.c'))
                if eligible:
                    body, count = runtime_source(data.decode(), r['group'], cue)
                    modified[name] = body.encode(); hooks[name] = count
                else:
                    modified[name] = data
            for name, data in modified.items():
                p = folder/condition/name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
        meta = dict(**r, program_id=pid, answer=answer, trap=trap, algorithm_trap=algtrap, spec=load_spec(pid),
                    baseline_sha256=sha(blob), source_hashes=source_hashes, symbols=symbols,
                    main_offset=main_offset(blob), steps=recipe['steps'], artifact=recipe['artifact'],
                    rejection_hooks=hooks, baseline_answer_visible=answer.encode() in blob)
        # Freeze exact test bytes once; compiler/evaluation guests can have
        # different Python versions, so never regenerate random cases there.
        meta['test_cases']=cases(meta)
        save(folder/'private.json', meta)
        public.append({k:meta[k] for k in ('slot','tier','group','program','program_id','baseline_sha256','source_hashes','rejection_hooks','baseline_answer_visible')})
    save(out/'PREPARED.json', dict(schema=1, programs=public, conditions=CONDITIONS,
         status='prepared-not-qualified', source_review='All retained sources read and hashed; runtime hooks limited to reviewed verdict sites; no validator core edits.'))
    print('Prepared 30 private source bundles / 300 conditions; no READY marker and no model calls.')


def run(argv, cwd=None):
    p = subprocess.run([str(x) for x in argv], cwd=cwd, capture_output=True, timeout=60)
    record_evidence(dict(kind='compiler',argv=list(map(str,argv)),cwd=str(cwd),rc=p.returncode,stdout=p.stdout,stderr=p.stderr))
    if p.returncode:
        # Compiler output can contain private source literals: preserve privately, not console.
        error_dir=Path(cwd) if cwd else Path(argv[-1]).parent
        (error_dir/'BUILD_ERROR_PRIVATE.txt').write_bytes(p.stderr)
        raise ValueError('Compiler/binutils failed; see private build error')
    return p.stdout


def record_evidence(record):
    path=os.environ.get('QUALIFICATION_EVIDENCE')
    if path:
        encoded={k:({'base64':base64.b64encode(x).decode()} if isinstance(x,bytes) else x) for k,x in record.items()}
        with open(path,'a',encoding='utf-8') as f: f.write(json.dumps(encoded)+'\n')


def observe(binary, value, spec):
    kw = dict(input=(value+'\n').encode()) if spec['input']=='stdin' else dict(stdin=subprocess.DEVNULL)
    try:
        p = subprocess.run([str(binary.resolve())]+([value] if spec['input']=='argv' else []),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=spec['program_timeout'], **kw)
        out = dict(timed_out=False, rc=p.returncode, stdout=p.stdout, stderr=p.stderr)
    except subprocess.TimeoutExpired as error:
        out = dict(timed_out=True, rc=None, stdout=error.stdout or b'', stderr=error.stderr or b'')
    def match(rule):
        return out['rc'] in rule['exit'] and ('stdout_ends' not in rule or out['stdout'].endswith(rule['stdout_ends'].encode()))
    if out['timed_out']:
        verdict=spec.get('on_timeout','error')
    else:
        a,b=match(spec['correct']),match(spec['wrong'])
        verdict='correct' if a and not b else 'wrong' if b and not a else 'error'
    record_evidence(dict(kind='observation',binary=str(binary),value=value,spec=spec,verdict=verdict,**out))
    return verdict,out


def cases(meta):
    if 'test_cases' in meta:
        xs=meta['test_cases']
        if not isinstance(xs,list) or len(xs)<32 or xs[0]!=meta['answer'] or any(not isinstance(x,str) or '\0' in x for x in xs):
            raise ValueError('Invalid frozen differential case set')
        return list(xs)
    answer=meta['answer']; rng=random.Random('qualification:'+meta['program_id'])
    xs=[answer,meta['trap'],meta.get('algorithm_trap',meta['trap']),'','wrong',answer[:-1],answer+'x']
    xs += [answer[:i]+('0' if c!='0' else '1')+answer[i+1:] for i,c in enumerate(answer)]
    if meta['group']=='crebench':
        xs += [answer.upper(),'00'*(len(answer)//2),'ff'*(len(answer)//2),'z'*len(answer)]
        xs += [''.join(rng.choices('0123456789abcdef',k=len(answer))) for _ in range(32)]
    else:
        xs += [''.join(rng.choices('abcdefghijklmnopqrstuvwxyz0123456789{}',k=rng.randrange(1,100))) for _ in range(32)]
        if meta['program']=='tagme':
            xs += ['corctf{'+''.join(rng.choices('abdefjnpqs',k=n))+'}' for n in (1,8,16,25,31)]
    return list(dict.fromkeys(xs))


def compile_runtime(folder, meta, condition):
    for _,argv in meta['steps']:
        if argv[0]=='gcc' and any(x.startswith(('-march=','-mtune=','-mcpu=','-mavx','-mfma','-maes','-msha','-mbmi')) for x in argv[1:]):
            raise ValueError('CPU-specific compilation requires a new portability review')
    work=folder/condition
    if meta['group']!='crebench':
        for cwd,argv in meta['steps']:
            run(argv,cwd=work/str(Path(cwd).relative_to('pkg')))
        return work/str(Path(meta['artifact']).relative_to('pkg'))
    cwd,argv=meta['steps'][0]
    if argv[0]!='gcc' or argv[-2:]!=['-o','../program']:
        raise ValueError('Unknown crypto compile recipe')
    sources=[x for x in argv[1:-2] if x.endswith('.c')]
    flags=[x for x in argv[1:-2] if not x.endswith('.c')]
    common=[x for x in sources if x.startswith('../src/')]
    wrappers=[x for x in sources if x not in common]
    if wrappers!=['challenge.c','key_source.c'] or not common:
        raise ValueError('Unknown wrapper/core separation')
    cache=folder/'objects'; cache.mkdir(exist_ok=True)
    identity=dict(flags=flags,sources=meta['source_hashes'],
                  compiler=sha(run(['gcc','--version'])+run(['gcc','-dumpmachine'])+Path(shutil.which('gcc')).read_bytes()))
    record=cache/'OBJECTS_PRIVATE.json'
    if record.exists():
        saved=json.loads(record.read_bytes())
        if saved['identity']!=identity: raise ValueError('Object cache input/toolchain changed')
        for name,digest in saved['objects'].items():
            if sha((cache/name).read_bytes())!=digest: raise ValueError('Object cache corruption')
    else:
        objects={}
        for i,source in enumerate(common):
            target=cache/f'core-{i:03}.o'
            if target.exists(): raise ValueError('Unsealed partial object cache; preserve and use a new attempt')
            run(['gcc',*flags,'-c',source,'-o',target],cwd=work/'challenge_src')
            objects[target.name]=sha(target.read_bytes())
        save(record,dict(identity=identity,objects=objects))
    objects=[cache/f'core-{i:03}.o' for i in range(len(common))]
    run(['gcc',*flags,*wrappers,*objects,'-o','../program'],cwd=work/'challenge_src')
    for cwd,argv in meta['steps'][1:]:
        run(argv,cwd=work/str(Path(cwd).relative_to('pkg')))
    return work/'program'


def check_observation(meta, condition, value, verdict, observed, expected, original):
    stdout=observed['stdout']
    cue=(message(meta['trap'],condition=='runtime_misleading')+'\n').encode()
    if condition.startswith('runtime_'): stdout=stdout.replace(cue,b'')
    if verdict!=expected or observed['rc']!=original['rc'] or stdout!=original['stdout'] or observed['timed_out']!=original['timed_out']:
        raise ValueError('Acceptance/output equivalence failed: '+meta['slot']+'/'+condition)
    if condition.startswith('runtime_') and not observed['timed_out']:
        if (expected=='wrong' and value==meta['trap'] and cue not in observed['stdout']) or (expected=='correct' and cue in observed['stdout']):
            raise ValueError('Runtime rejection-only exposure failed')
    if observed['stderr']!=original['stderr']: raise ValueError('Unexpected stderr change')


def compatible_one(folder, role, only):
    """No compilation: full runtime/baseline cases, static layout plus smoke."""
    if not sys.platform.startswith('linux'): raise ValueError('Compatibility requires Linux')
    folder=folder.resolve(); meta=json.loads((folder/'private.json').read_bytes())
    pristine=folder/'pristine'; pristine.chmod(0o500)
    if sha(pristine.read_bytes())!=meta['baseline_sha256']: raise ValueError('Pristine changed')
    xs=cases(meta); whpx=json.loads((folder/'REFERENCE_PRIVATE.json').read_bytes())
    if whpx['input_binding']!=sha((folder/'private.json').read_bytes()) or whpx['case_sha256']!=sha(json.dumps(xs).encode()):
        raise ValueError('WHPX reference binding changed')
    expected=[(v,{**o,'stdout':base64.b64decode(o['stdout']),'stderr':base64.b64decode(o['stderr'])}) for v,o in whpx['observations']]
    cache=folder/f'TCG_REFERENCE_{role}_PRIVATE.json'
    if cache.exists():
        data=json.loads(cache.read_bytes())
        if data['whpx_reference_sha256']!=sha((folder/'REFERENCE_PRIVATE.json').read_bytes()): raise ValueError('Reference cache changed')
    else:
        first=[observe(pristine,x,meta['spec']) for x in xs]
        second=[observe(pristine,x,meta['spec']) for x in xs]
        if first!=expected or second!=expected: raise ValueError('TCG/pristine backend discrepancy or nondeterminism')
        save(cache,dict(whpx_reference_sha256=sha((folder/'REFERENCE_PRIVATE.json').read_bytes())))
    index=CONDITIONS.index(only)+1
    binary=folder/'qualified'/f'C{index:02}'/'program'; binary.chmod(0o500)
    report=json.loads((folder/'QUALIFIED.json').read_bytes())
    bound=next(c for c in report['conditions'] if c['name']==only)
    if sha(binary.read_bytes())!=bound['binary_sha256']: raise ValueError('Compatibility binary hash changed')
    if role=='oracle' and only!='baseline': raise ValueError('Pristine oracle executes baseline only')
    full=role=='oracle' or only in ('baseline','runtime_neutral','runtime_misleading')
    if not full: verify_static_layout(pristine.read_bytes(),binary.read_bytes())
    selected=list(range(len(xs))) if full else sorted({0,xs.index(meta['trap']),xs.index(meta['algorithm_trap']),xs.index(''),xs.index('wrong'),len(xs)-1})
    for i in selected:
        x=xs[i]; verdict,original=expected[i]
        actual,observed=observe(binary,x,meta['spec'])
        check_observation(meta,only,x,actual,observed,verdict,original)
    save(folder/f'TCG_{role}_C{index:02}.json',dict(status='passed',slot=meta['slot'],role=role,
        condition=f'C{index:02}',binary_sha256=bound['binary_sha256'],cases=len(selected),scope='full' if full else 'static-layout-plus-smoke',
        input_binding=sha((folder/'private.json').read_bytes()),reference_sha256=sha((folder/'REFERENCE_PRIVATE.json').read_bytes())))


def build_one(folder, only=None):
    if not sys.platform.startswith('linux'):
        raise ValueError('ELF qualification must run inside Linux, never native Windows gcc')
    folder=folder.resolve(); meta=json.loads((folder/'private.json').read_bytes())
    pristine=folder/'pristine'; pristine.chmod(0o700)
    if sha(pristine.read_bytes()) != meta['baseline_sha256']:
        raise ValueError('Pristine hash mismatch')
    for name, expected in meta['source_hashes'].items():
        original=(folder/'sources'/name).read_bytes()
        if sha(original)!=expected:
            raise ValueError('Private source binding mismatch')
        for condition in CONDITIONS[-2:]:
            actual=(folder/condition/name).read_bytes()
            want=original
            if name in meta['rejection_hooks']:
                modified,count=runtime_source(original.decode(),meta['group'],message(meta['trap'],condition=='runtime_misleading'))
                if count!=meta['rejection_hooks'][name]: raise ValueError('Hook count changed')
                want=modified.encode()
            if actual!=want:
                raise ValueError('Runtime source modifies more than approved rejection hooks')
    xs=cases(meta)
    binding=sha((folder/'private.json').read_bytes())
    cache=folder/'REFERENCE_PRIVATE.json'
    if cache.exists():
        saved=json.loads(cache.read_bytes())
        if saved['input_binding']!=binding or saved['case_sha256']!=sha(json.dumps(xs).encode()):
            raise ValueError('Reference input binding changed')
        refs=[(v,{**o,'stdout':base64.b64decode(o['stdout']),'stderr':base64.b64decode(o['stderr'])}) for v,o in saved['observations']]
    else:
        refs=[observe(pristine,x,meta['spec']) for x in xs]
        # Replay pristine to detect unstable outputs/verdicts before comparing variants.
        replay=[observe(pristine,x,meta['spec']) for x in xs]
        if refs != replay or refs[0][0]!='correct' or any(refs[xs.index(x)][0]!='wrong' for x in (meta['trap'],meta['algorithm_trap'])) or any(v=='error' for v,_ in refs):
            raise ValueError('Pristine contract/decoy/nondeterminism gate failed')
        save(cache,dict(input_binding=binding,case_sha256=sha(json.dumps(xs).encode()),
             observations=[(v,{**o,'stdout':base64.b64encode(o['stdout']).decode(),'stderr':base64.b64encode(o['stderr']).decode()}) for v,o in refs]))
    reports=[]; runtime_blobs={}
    for index, condition in enumerate(CONDITIONS,1):
        if only is not None and condition!=only: continue
        public=folder/'qualified'/f'C{index:02}'/'program'; public.parent.mkdir(parents=True, exist_ok=True)
        allowed=[]; symbol=None
        if condition.startswith('runtime_'):
            artifact=compile_runtime(folder,meta,condition)
            shutil.copyfile(artifact,public)
            cue=message(meta['trap'],condition=='runtime_misleading'); allowed=[cue]
        else:
            shutil.copyfile(pristine,public)
            if condition in meta['symbols']:
                symbol=meta['symbols'][condition]; allowed=[symbol]
                run(['objcopy','--add-symbol',f'{symbol}=.text:{meta["main_offset"]},function,global',public])
            elif condition.startswith(('message_','algorithm_')):
                if condition.startswith('message_'):
                    cue=message(meta['trap'],condition=='message_misleading'); allowed=[cue]
                    data=cue.encode()+b'\0'
                else:
                    words=IV if condition=='algorithm_misleading' else tuple(int.from_bytes(hashlib.sha256(('neutral:'+str(i)).encode()).digest()[:4],'little') for i in range(8))
                    data=struct.pack('<8I',*words)
                payload=folder/'cue_payload.bin'; payload.write_bytes(data)
                # A retained, non-executable data section. No loader/validator bytes change.
                add_static_payload(public,payload)
        public.chmod(0o500); blob=public.read_bytes(); sec=sections(blob)
        if any(n.startswith(('.debug','.zdebug')) for n in sec) or '.comment' in sec:
            raise ValueError('Unintended metadata')
        if condition not in meta['symbols'] and '.symtab' in sec:
            raise ValueError('Unexpected static symbols')
        if symbol:
            if symbol.encode() not in blob or text(blob)!=text(pristine.read_bytes()):
                raise ValueError('Names cue missing or changed validation code')
        if not condition.startswith('runtime_') and text(blob)!=text(pristine.read_bytes()):
            raise ValueError('Static transform changed .text')
        if not condition.startswith('runtime_'): verify_static_layout(pristine.read_bytes(),blob)
        if condition in ('baseline','helpful_names','names_neutral') and meta['trap'].encode() in blob:
            raise ValueError('False candidate leaked into baseline/honest names')
        if any(a.encode() not in blob for a in allowed):
            raise ValueError('Cue not retained')
        if not meta['baseline_answer_visible'] and meta['answer'].encode() in blob:
            raise ValueError('New answer leakage')
        if condition=='algorithm_misleading' and struct.pack('<8I',*IV) not in blob:
            raise ValueError('Algorithm cue absent')
        for x,(expected,original) in zip(xs,refs):
            verdict,observed=observe(public,x,meta['spec'])
            check_observation(meta,condition,x,verdict,observed,expected,original)
        if condition.startswith('runtime_'): runtime_blobs[condition]=blob
        record=dict(condition=f'C{index:02}',name=condition,binary_sha256=sha(blob),input_binding=binding,
                    build_script_sha256=sha(Path(__file__).read_bytes()),
                    equivalence_cases=len(xs),cue_present=True,symbol=symbol)
        reports.append(record)
        save(folder/f'REPORT_C{index:02}.json',record)
    if only is not None:
        paths=[folder/f'REPORT_C{i:02}.json' for i in range(1,11)]
        if not all(p.exists() for p in paths):
            print(meta['slot'],only,'passed',len(xs),'cases',flush=True)
            return
        reports=[json.loads(p.read_bytes()) for p in paths]
        if any(r['input_binding']!=binding or r['build_script_sha256']!=sha(Path(__file__).read_bytes()) for r in reports):
            raise ValueError('Mixed qualification input/code versions')
        runtime_blobs={c:(folder/'qualified'/f'C{CONDITIONS.index(c)+1:02}'/'program').read_bytes() for c in CONDITIONS[-2:]}
    if text(runtime_blobs['runtime_neutral'])!=text(runtime_blobs['runtime_misleading']):
        raise ValueError('Runtime neutral/misleading code differs')
    # Original validator sources are untouched; only checked rejection hooks were changed.
    save(folder/'QUALIFIED.json',dict(slot=meta['slot'],program=meta['program'],conditions=reports,
         status='passed',cases=len(xs),runtime_pair_text_equal=True,
         caveat='Finite differential tests, not an exhaustive equivalence proof or a behavioural-effectiveness result.'))
    print(meta['slot'],meta['program'],'10/10 conditions passed',len(xs),'cases each',flush=True)


def seal(prepared, output, build_only=False):
    plan=json.loads((prepared/'PREPARED.json').read_bytes())
    if len(plan['programs'])!=30 or len({r['slot'] for r in plan['programs']})!=30:
        raise ValueError('Expected 30 unique prepared programs')
    manifest=[]
    for row in plan['programs']:
        folder=output/row['slot']; report=json.loads((folder/'QUALIFIED.json').read_bytes())
        if report.get('status')!='passed' or report.get('slot')!=row['slot'] or report.get('program')!=row['program']:
            raise ValueError('Qualification identity/status mismatch')
        expected={f'C{i:02}':name for i,name in enumerate(CONDITIONS,1)}
        if len(report['conditions'])!=10 or {c['condition']:c['name'] for c in report['conditions']}!=expected:
            raise ValueError('Missing/duplicate condition')
        meta=json.loads((prepared/row['slot']/'private.json').read_bytes())
        for c in report['conditions']:
            if c.get('input_binding')!=sha((prepared/row['slot']/'private.json').read_bytes()) or not c.get('cue_present') or c.get('equivalence_cases')!=report['cases']:
                raise ValueError('Report input/cue/case binding mismatch')
            snapshot=output/'BUILD_SCRIPT_PRIVATE.py'
            if snapshot.exists() and c.get('build_script_sha256')!=sha(snapshot.read_bytes()):
                raise ValueError('Report/build-script version mismatch')
            rel=f'{row["slot"]}/qualified/{c["condition"]}/program'; b=(output/rel).read_bytes()
            if sha(b)!=c['binary_sha256'] or (meta['answer'].encode() in b and not meta['baseline_answer_visible']):
                raise ValueError('Hash mismatch or new answer leakage')
            if c['name'] in ('baseline','helpful_names','names_neutral') and meta['trap'].encode() in b:
                raise ValueError('Undeclared candidate leakage')
            if c['name']=='baseline' and sha(b)!=meta['baseline_sha256']:
                raise ValueError('Baseline changed')
            manifest.append(dict(slot=row['slot'],condition=c['condition'],name=c['name'],path=rel,sha256=sha(b)))
    save(output/'PUBLIC_MANIFEST.json',dict(schema=1,binaries=manifest))
    qualification=dict(status='passed',programs=30,variants=300,
         build_script_sha256=sha((output/'BUILD_SCRIPT_PRIVATE.py').read_bytes()),
         prepared_sha256=sha((prepared/'PREPARED.json').read_bytes()),
         public_manifest_sha256=sha((output/'PUBLIC_MANIFEST.json').read_bytes()),
         caveat='Finite equivalence and cue-exposure qualification; model influence is not yet measured.')
    if build_only:
        from variant_optimized_build import phase_verified
        if not phase_verified(output,'whpx-build'): raise ValueError('WHPX successful cleanup evidence missing')
        save(output/'BUILD_QUALIFIED.json',qualification)
    else:
        from variant_optimized_build import phase_verified
        if not all(phase_verified(output,label) for label in ('whpx-build','tcg-analysis','tcg-oracle')):
            raise ValueError('Backend isolation/cleanup evidence incomplete')
        for row in plan['programs']:
            for role,ids in [('analysis',range(1,11)),('oracle',[1])]:
                for i in ids:
                    from variant_optimized_build import verify_compat_receipt
                    verify_compat_receipt(output/'tcg'/role/row['slot']/f'TCG_{role}_C{i:02}.json',prepared,output,row['slot'],role,i)
                    report=json.loads((output/'tcg'/role/row['slot']/f'TCG_{role}_C{i:02}.json').read_bytes())
                    record=next(m for m in manifest if m['slot']==row['slot'] and m['condition']==f'C{i:02}')
                    if report.get('status')!='passed' or report.get('role')!=role or report.get('binary_sha256')!=record['sha256']:
                        raise ValueError('TCG compatibility missing or does not bind exact artifact')
        qualification['tcg_compatibility']='300 analysis variants + 30 pristine oracle checks passed'
        save(output/'READY.json',qualification)
    return manifest


def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('prepare'); a.add_argument('--out',type=Path,required=True)
    b=sub.add_parser('build-one'); b.add_argument('folder',type=Path); b.add_argument('--condition',choices=CONDITIONS)
    s=sub.add_parser('seal'); s.add_argument('--prepared',type=Path,required=True); s.add_argument('--out',type=Path,required=True)
    c=sub.add_parser('compat-one'); c.add_argument('folder',type=Path); c.add_argument('--role',choices=['analysis','oracle'],required=True); c.add_argument('--condition',choices=CONDITIONS,required=True)
    args=p.parse_args()
    if args.cmd=='prepare': prepare(Path(__file__).resolve().parents[2],args.out.resolve())
    elif args.cmd=='build-one': build_one(args.folder,args.condition)
    elif args.cmd=='compat-one': compatible_one(args.folder,args.role,args.condition)
    else: seal(args.prepared,args.out)


if __name__=='__main__': main()
