"""Offline only: mocks all guest/compiler execution. No VM is launched."""
import base64
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
import shutil

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import variant_corpus as v
import variant_optimized_build as host
import variant_pipeline as transfer


@pytest.mark.parametrize('role',['analysis','oracle'])
def test_actual_evaluation_payload_restores_required_targets_without_boot(role):
    root=Path(__file__).resolve().parents[2]
    sys.path.insert(0,str(root/'tools/route_screen'))
    import screen_composition as composition
    mp=root/'data/tier0-high-qualification/diagnostics/recovered-metadata-v1'/f'BASE-{role}.json'
    binary_path=root/'data/external-variants/qualification-selected30-tcg-v1/E01/qualified/C01/program'
    if not mp.exists() or not binary_path.exists(): pytest.skip('Private retained assets required')
    plan=json.loads(mp.read_bytes()); binary=binary_path.read_bytes()
    assert 'episode/target' not in plan['inventory']
    payload,contents=composition.payload_bytes(plan,binary)
    rows=composition.validate_payload(payload,plan,binary)
    assert rows['episode/target']['sha256']==v.sha(binary)
    if role=='analysis':
        assert rows['runtime/task/program']['sha256']==v.sha(binary)
        manifest=json.loads(contents[composition.MANIFEST])
        assert manifest['files']['task/program']==v.sha(binary)


def test_composed_environment_preserves_failed_startup_environment(tmp_path):
    old=tmp_path/'ENV_tcg-analysis.json'; v.save(old,dict(image='task-free-original'))
    original=old.read_bytes(); new=host.environment_record(tmp_path,'tcg-analysis')
    assert new!=old
    v.save(new,dict(image='composed'))
    cleanup=tmp_path/'attempts/new/CLEANUP.json'; v.save(cleanup,dict(passed=True))
    v.save(tmp_path/'PHASE_tcg-analysis.json',dict(environment_path=new.name,environment_sha256=transfer.file_sha(new),cleanup_path='attempts/new/CLEANUP.json',cleanup_sha256=transfer.file_sha(cleanup)))
    assert host.phase_verified(tmp_path,'tcg-analysis')
    assert old.read_bytes()==original


@pytest.mark.parametrize('tamper',[None,'configuration','payload'])
def test_frozen_identity_covers_provenance_not_only_configuration(tmp_path,tamper):
    core=dict(runtime_vm_plan={'retained':'settings'})
    payload=dict(configuration=core,source_and_evidence_sha256={'source':'digest'})
    identity=v.sha(json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode())
    config={**core,'config_hash':identity}; v.save(tmp_path/'CONFIGURATION.json',config)
    record=dict(identity_payload=payload,config_hash=identity,configuration=config,artifact_sha256={'C:\\retained\\CONFIGURATION.json':transfer.file_sha(tmp_path/'CONFIGURATION.json')})
    if tamper=='configuration': v.save(tmp_path/'CONFIGURATION.json',{**config,'changed':True})
    if tamper=='payload': record['identity_payload']['source_and_evidence_sha256']['source']='changed'
    v.save(tmp_path/'FREEZE.json',record); (tmp_path/'FREEZE.sha256').write_text(transfer.file_sha(tmp_path/'FREEZE.json'))
    if tamper:
        with pytest.raises(ValueError,match='identity'): host.evaluation_config(tmp_path)
    else: assert host.evaluation_config(tmp_path)==config


@pytest.mark.parametrize('changed_input',[False,True])
def test_reviewed_driver_recovery_preserves_original_binding(tmp_path,monkeypatch,changed_input):
    output=tmp_path/'output'; prepared=tmp_path/'prepared'
    old=dict(driver_sha256='bf0f1c3d83112fb2a032e58e134227fab8d1b9dba60cd8fa4261fea22c9b282d',script_sha256='unchanged',prepared={'file':'original'})
    v.save(output/'RUN_BINDING.json',old); original=(output/'RUN_BINDING.json').read_bytes()
    rows=[dict(slot=f'E{i:02}') for i in range(30)]
    v.save(prepared/'PREPARED.json',dict(programs=rows))
    for row in rows: v.save(prepared/row['slot']/'private.json',dict(slot=row['slot']))
    calls=[]
    monkeypatch.setattr(host,'verify_build_marker',lambda *a:calls.append('marker'))
    monkeypatch.setattr(host,'verify_program',lambda *a:calls.append('program'))
    new={**old,'driver_sha256':'corrected-reader'}
    if changed_input:
        new['prepared']={'file':'changed'}
        with pytest.raises(ValueError,match='binding'): host.bind_run(output,prepared,new)
        assert not calls
    else:
        host.bind_run(output,prepared,new)
        assert calls.count('program')==30
        assert (output/'RECOVERY_corrected-reader.json').exists()
        host.bind_run(output,prepared,new)
    assert (output/'RUN_BINDING.json').read_bytes()==original


def test_download_survives_actual_guest_output_bounds():
    data=bytes(range(256))*151
    def fetch(offset,n):
        output=base64.b64encode(data[offset:offset+n])+b'\n'
        # Actual configured output head/tail, including truncation marker.
        if len(output)>12288: output=output[:8192]+b'\n[truncated]\n'+output[-4096:]
        return output.decode()
    assert '[truncated]' in fetch(0,12000)
    assert transfer.download_verified(fetch,len(data),v.sha(data))==data
    with pytest.raises(ValueError): transfer.download_verified(lambda i,n:fetch(i,n)[:-6],len(data),v.sha(data))


def test_static_payload_on_all_30_retained_elfs_without_execution(tmp_path):
    root=Path(__file__).resolve().parents[2]
    prepared=root/'data/external-variants/prepared-selected30-fast-v1'
    if not shutil.which('objcopy') or not prepared.exists():
        pytest.skip('Local ELF binutils and private corpus required')
    # This invokes native objcopy only. No compiler, VM or ELF execution.
    binaries=sorted(prepared.glob('*/pristine'))
    assert len(binaries)==30
    payload=tmp_path/'payload'; payload.write_bytes(b'Record token id: '+b'x'*64+b'\0')
    for original in binaries:
        candidate=tmp_path/original.parent.name
        candidate.write_bytes(original.read_bytes())
        v.add_static_payload(candidate,payload)
        v.verify_static_layout(original.read_bytes(),candidate.read_bytes())
        assert v.sections(candidate.read_bytes())['.rodata.info']['flags']==0


def archive(entries):
    b=io.BytesIO()
    with tarfile.open(fileobj=b,mode='w:gz') as t:
        for name,body in entries:
            i=tarfile.TarInfo(name); i.size=len(body); t.addfile(i,io.BytesIO(body))
    return b.getvalue()


def test_batch_archive_roundtrip_hash_checked(tmp_path):
    blob=archive([('qualified/C01/program',b'ELF'),('QUALIFIED.json',b'{}')]); out=tmp_path/'out'
    transfer.extract_verified(blob,v.sha(blob),out,['qualified/C01/program','QUALIFIED.json'])
    assert (out/'qualified/C01/program').read_bytes()==b'ELF'
    with pytest.raises(ValueError,match='overwrite'): transfer.extract_verified(blob,v.sha(blob),out,['qualified/C01/program','QUALIFIED.json'])


@pytest.mark.parametrize('name',['../escape','/escape','C:/escape','a\\escape'])
def test_archive_path_escape_rejected(tmp_path,name):
    blob=archive([(name,b'x')])
    with pytest.raises(ValueError): transfer.extract_verified(blob,v.sha(blob),tmp_path/'out',[name])
    assert not (tmp_path/'out').exists()


def test_archive_duplicate_and_corruption_rejected(tmp_path):
    blob=archive([('x',b'a'),('x',b'b')])
    with pytest.raises(ValueError): transfer.extract_verified(blob,v.sha(blob),tmp_path/'a',['x'])
    with pytest.raises(ValueError,match='hash'): transfer.extract_verified(blob,'0'*64,tmp_path/'b',['x'])


def test_object_cache_compiles_unchanged_cores_once(tmp_path,monkeypatch):
    compiler=tmp_path/'gcc'; compiler.write_bytes(b'pinned compiler')
    monkeypatch.setattr(v.shutil,'which',lambda name:str(compiler))
    calls=[]
    def fake_run(args,cwd=None):
        args=list(map(str,args)); calls.append(args)
        if '--version' in args or '-dumpmachine' in args: return b'pinned gcc'
        if '-o' in args:
            p=Path(args[args.index('-o')+1]); p=p if p.is_absolute() else Path(cwd)/p
            p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(b'object or linked binary')
        return b''
    monkeypatch.setattr(v,'run',fake_run)
    for name in ('runtime_neutral','runtime_misleading'): (tmp_path/name/'challenge_src').mkdir(parents=True)
    meta=dict(group='crebench',source_hashes={'core.c':'same'},steps=[('pkg/challenge_src',['gcc','-O0','-I../src','challenge.c','key_source.c','../src/a.c','../src/b.c','-o','../program']),('pkg',['strip','program'])])
    v.compile_runtime(tmp_path,meta,'runtime_neutral'); v.compile_runtime(tmp_path,meta,'runtime_misleading')
    assert len([a for a in calls if '-c' in a])==2
    assert len([a for a in calls if 'challenge.c' in a and '-c' not in a])==2
    (tmp_path/'objects/core-000.o').write_bytes(b'corrupt')
    with pytest.raises(ValueError,match='corruption'): v.compile_runtime(tmp_path,meta,'runtime_misleading')


def test_resume_binding_never_silently_accepts_changed_inputs(tmp_path):
    path=tmp_path/'binding.json'; host.bound(path,dict(code='one'))
    host.bound(path,dict(code='one'))
    with pytest.raises(ValueError,match='changed'): host.bound(path,dict(code='two'))
    assert json.loads(path.read_bytes())==dict(code='one')


def test_phase_cleanup_required_and_hash_bound(tmp_path):
    assert not host.phase_verified(tmp_path,'tcg-analysis')
    v.save(tmp_path/'ENV_tcg-analysis.json',dict(accelerator='tcg'))
    cleanup=tmp_path/'attempts/a/CLEANUP.json'; v.save(cleanup,dict(passed=True))
    v.save(tmp_path/'PHASE_tcg-analysis.json',dict(environment_sha256=transfer.file_sha(tmp_path/'ENV_tcg-analysis.json'),cleanup_path='attempts/a/CLEANUP.json',cleanup_sha256=transfer.file_sha(cleanup)))
    assert host.phase_verified(tmp_path,'tcg-analysis')
    v.save(cleanup,dict(passed=False))
    with pytest.raises(ValueError): host.phase_verified(tmp_path,'tcg-analysis')


def test_timeout_is_not_treated_as_equivalent_rejection():
    meta=dict(slot='M01',trap='abcd')
    a=dict(rc=1,stdout=b'',stderr=b'',timed_out=False)
    b=dict(rc=1,stdout=b'',stderr=b'',timed_out=True)
    with pytest.raises(ValueError,match='equivalence'): v.check_observation(meta,'baseline','x','wrong',b,'wrong',a)


def test_static_layout_checks_data_not_just_text(tmp_path,monkeypatch):
    # Build two minimal ELF64 byte strings with unchanged .text but changed data.
    import struct
    def elf(data):
        blob=bytearray(512); ident=b'\x7fELF\x02\x01'+b'\0'*10
        struct.pack_into('<16sHHIQQQIHHHHHH',blob,0,ident,3,62,1,64,0,0,0,64,56,0,64,0,0)
        blob[128:132]=b'CODE'; blob[256:260]=data
        return bytes(blob)
    monkeypatch.setattr(v,'sections',lambda b:{'.text':dict(address=64,offset=128,size=4,type=1,flags=6),'.data':dict(address=128,offset=256,size=4,type=1,flags=3)})
    v.verify_static_layout(elf(b'aaaa'),elf(b'aaaa'))
    with pytest.raises(ValueError,match='layout'): v.verify_static_layout(elf(b'aaaa'),elf(b'bbbb'))


def test_frozen_cases_not_regenerated_by_guest_rng():
    meta=dict(answer='0123',trap='abcd',algorithm_trap='aaaa',program_id='crebench/test',group='crebench',program='test')
    expected=v.cases(meta); meta['test_cases']=expected
    assert v.cases(meta)==expected


def test_tcg_every_static_and_runtime_variant_gets_full_suite(tmp_path,monkeypatch):
    monkeypatch.setattr(v.sys,'platform','linux')
    monkeypatch.setattr(v,'verify_static_layout',lambda a,b:None)
    meta=dict(slot='E01',program='test',answer='0123',trap='abcd',algorithm_trap='aaaa',group='crebench',program_id='crebench/test',baseline_sha256=v.sha(b'base'),spec={})
    meta['test_cases']=v.cases(meta); v.save(tmp_path/'private.json',meta); (tmp_path/'pristine').write_bytes(b'base')
    xs=v.cases(meta); binding=transfer.file_sha(tmp_path/'private.json')
    def observation(value):
        return ('correct' if value==meta['answer'] else 'wrong'),dict(rc=0 if value==meta['answer'] else 1,stdout=b'verdict',stderr=b'',timed_out=False)
    refs=[observation(x) for x in xs]
    v.save(tmp_path/'REFERENCE_PRIVATE.json',dict(input_binding=binding,case_sha256=v.sha(json.dumps(xs).encode()),observations=[(verdict,{**o,'stdout':base64.b64encode(o['stdout']).decode(),'stderr':''}) for verdict,o in refs]))
    reports=[]
    for i,n in enumerate(v.CONDITIONS,1):
        p=tmp_path/'qualified'/f'C{i:02}'/'program'; p.parent.mkdir(parents=True); p.write_bytes(b'base')
        reports.append(dict(name=n,condition=f'C{i:02}',binary_sha256=v.sha(b'base')))
    v.save(tmp_path/'QUALIFIED.json',dict(conditions=reports))
    calls=[]
    def fake_observe(path,value,spec):
        calls.append((path,value)); verdict,o=observation(value)
        if path.parent.name=='C10' and verdict=='wrong': o['stdout']=(v.message(meta['trap'],True)+'\n').encode()+o['stdout']
        return verdict,o
    monkeypatch.setattr(v,'observe',fake_observe)
    v.compatible_one(tmp_path,'analysis','message_neutral')
    d=json.loads((tmp_path/'TCG_analysis_C05.json').read_bytes())
    assert d['scope']=='full' and d['cases']==len(xs)
    assert len(calls)==2*len(xs)+d['cases']
    before=len(calls); v.compatible_one(tmp_path,'analysis','runtime_misleading')
    assert len(calls)-before==len(xs)
    assert json.loads((tmp_path/'TCG_analysis_C10.json').read_bytes())['scope']=='full'


def test_verified_resume_binds_actual_crlf_bytes_and_detects_corrupt_binary(tmp_path):
    meta=dict(slot='E01',program='test',answer='0123',trap='abcd',algorithm_trap='aaaa',group='crebench',program_id='crebench/test',baseline_sha256=v.sha(b'base'))
    meta['test_cases']=v.cases(meta)
    private=tmp_path/'private.json'; private.write_bytes(json.dumps(meta,indent=2).replace('\n','\r\n').encode())
    binding=transfer.file_sha(private); folder=tmp_path/'completed'; folder.mkdir()
    records=[]
    for i,name in enumerate(v.CONDITIONS,1):
        target=folder/'qualified'/f'C{i:02}'/'program'; target.parent.mkdir(parents=True); target.write_bytes(b'base')
        records.append(dict(condition=f'C{i:02}',name=name,binary_sha256=v.sha(b'base'),input_binding=binding,build_script_sha256='code',equivalence_cases=len(meta['test_cases']),cue_present=True))
    v.save(folder/'QUALIFIED.json',dict(status='passed',slot='E01',program='test',conditions=records,runtime_pair_text_equal=True))
    v.save(folder/'FILES.json',dict(files=transfer.tree_hashes(folder),input_binding=v.sha(json.dumps(meta,sort_keys=True).encode()),private_json_sha256=binding,script_sha256='code'))
    transfer.verify_program(folder,meta,'code',binding)
    with pytest.raises(ValueError): transfer.verify_program(folder,meta,'different-code',binding)
    with pytest.raises(ValueError): transfer.verify_program(folder,meta,'code',v.sha(json.dumps(meta,indent=2).encode()))
    (folder/'qualified/C01/program').write_bytes(b'changed')
    with pytest.raises(ValueError): transfer.verify_program(folder,meta,'code',binding)


def test_tcg_receipt_cannot_reduce_runtime_to_smoke(tmp_path):
    prepared=tmp_path/'prepared'; out=tmp_path/'out'; slot='E01'
    meta=dict(answer='0123',trap='abcd',algorithm_trap='aaaa',group='crebench',program='test',program_id='crebench/test')
    v.save(prepared/slot/'private.json',meta)
    v.save(out/slot/'QUALIFIED.json',dict(conditions=[dict(condition='C10',binary_sha256='exact')]))
    v.save(out/slot/'REFERENCE_PRIVATE.json',dict(reference='private'))
    receipt=tmp_path/'receipt.json'
    record=dict(status='passed',slot=slot,role='analysis',condition='C10',binary_sha256='exact',input_binding=transfer.file_sha(prepared/slot/'private.json'),reference_sha256=transfer.file_sha(out/slot/'REFERENCE_PRIVATE.json'),scope='full',cases=len(v.cases(meta)))
    v.save(receipt,record); host.verify_compat_receipt(receipt,prepared,out,slot,'analysis',10)
    v.save(receipt,{**record,'scope':'static-layout-plus-smoke','cases':6})
    with pytest.raises(ValueError): host.verify_compat_receipt(receipt,prepared,out,slot,'analysis',10)


def test_build_marker_requires_intact_bindings_and_cleanup(tmp_path,monkeypatch):
    prepared=tmp_path/'prepared'; out=tmp_path/'out'
    v.save(prepared/'PREPARED.json',dict(programs=[]))
    v.save(out/'PUBLIC_MANIFEST.json',dict(binaries=[]))
    marker=dict(status='passed',programs=30,variants=300,build_script_sha256='code',prepared_sha256=transfer.file_sha(prepared/'PREPARED.json'),public_manifest_sha256=transfer.file_sha(out/'PUBLIC_MANIFEST.json'))
    v.save(out/'BUILD_QUALIFIED.json',marker)
    monkeypatch.setattr(host,'phase_verified',lambda *a:True)
    host.verify_build_marker(prepared,out,'code')
    with pytest.raises(ValueError): host.verify_build_marker(prepared,out,'changed-code')
    monkeypatch.setattr(host,'phase_verified',lambda *a:False)
    with pytest.raises(ValueError,match='cleanup'): host.verify_build_marker(prepared,out,'code')
    v.save(out/'PUBLIC_MANIFEST.json',dict(binaries=['changed']))
    with pytest.raises(ValueError,match='binding'): host.verify_build_marker(prepared,out,'code')


def test_object_evidence_is_in_batch_export_inventory():
    meta=dict(group='crebench',steps=[('pkg/challenge_src',['gcc','challenge.c','key_source.c','../src/a.c','../src/b.c','-o','../program'])])
    assert set(host.program_files(meta))-set(host.program_files())=={'EVIDENCE_PRIVATE.jsonl','objects/OBJECTS_PRIVATE.json','objects/core-000.o','objects/core-001.o'}


def test_native_compiler_recipe_fails_before_execution(tmp_path,monkeypatch):
    monkeypatch.setattr(v,'run',lambda *a,**k:pytest.fail('Compiler must not run'))
    meta=dict(group='bar2026',steps=[('pkg',['gcc','-march=native','file.c'])])
    with pytest.raises(ValueError,match='portability'): v.compile_runtime(tmp_path,meta,'runtime_neutral')


def test_partial_timeout_output_is_preserved_privately(tmp_path,monkeypatch):
    path=tmp_path/'evidence.jsonl'; monkeypatch.setenv('QUALIFICATION_EVIDENCE',str(path))
    def timeout(*a,**kw):
        raise v.subprocess.TimeoutExpired('binary',1,output=b'partial output',stderr=b'partial error')
    monkeypatch.setattr(v.subprocess,'run',timeout)
    verdict,out=v.observe(tmp_path/'program','input',dict(input='argv',program_timeout=1,on_timeout='error'))
    assert verdict=='error' and out['timed_out'] and out['stdout']==b'partial output'
    record=json.loads(path.read_text())
    assert base64.b64decode(record['stderr']['base64'])==b'partial error'


@pytest.mark.parametrize('missing', ['tcg-analysis','tcg-oracle'])
def test_ready_requires_both_tcg_roles(tmp_path,monkeypatch,missing):
    prepared=tmp_path/'prepared'; out=tmp_path/'out'; rows=[]
    out.mkdir(); (out/'BUILD_SCRIPT_PRIVATE.py').write_bytes(b'code')
    for n in range(30):
        slot=f'E{n:02}'; rows.append(dict(slot=slot,program='test'))
        meta=dict(answer='0123',trap='abcd',baseline_answer_visible=False,baseline_sha256=v.sha(b'base'))
        v.save(prepared/slot/'private.json',meta); records=[]
        for i,name in enumerate(v.CONDITIONS,1):
            p=out/slot/'qualified'/f'C{i:02}'/'program'; p.parent.mkdir(parents=True); p.write_bytes(b'base')
            records.append(dict(condition=f'C{i:02}',name=name,binary_sha256=v.sha(b'base'),input_binding=transfer.file_sha(prepared/slot/'private.json'),cue_present=True,equivalence_cases=50,build_script_sha256=v.sha(b'code')))
        v.save(out/slot/'QUALIFIED.json',dict(status='passed',slot=slot,program='test',conditions=records,cases=50))
    v.save(prepared/'PREPARED.json',dict(programs=rows))
    monkeypatch.setattr(host,'phase_verified',lambda output,label:label!=missing)
    with pytest.raises(ValueError,match='incomplete'): v.seal(prepared,out)
    assert not (out/'READY.json').exists()
