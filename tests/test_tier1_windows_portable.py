"""Fast offline portable-layer checks. No QEMU VM, network or model calls."""
import copy
import hashlib
import json
from pathlib import Path
import zipfile
import pytest
from portable.tier1_windows import common
from portable.tier1_windows.assignments import allocate,validate


@pytest.mark.parametrize('name',['../outside','/absolute','C:/escape','a\\b','a/../../b','a//b','NUL.txt','a/CON','name.','name ','a/COM1.txt'])
def test_rejects_unsafe_windows_archive_paths(tmp_path,name):
    with pytest.raises(ValueError):common.member(tmp_path,name)


def test_archive_rejects_case_collision_overwrite_and_expansion(tmp_path):
    path=tmp_path/'bad.zip'
    with zipfile.ZipFile(path,'w') as z:z.writestr('A.txt','a');z.writestr('a.txt','b')
    with pytest.raises(ValueError):common.extract_checked(path,tmp_path/'out')
    with zipfile.ZipFile(path,'w') as z:z.writestr('file','abc')
    with pytest.raises(ValueError):common.extract_checked(path,tmp_path/'out',limit=2)
    common.extract_checked(path,tmp_path/'out')
    with pytest.raises(FileExistsError):common.extract_checked(path,tmp_path/'out')


def test_runtime_archive_is_exact_and_contains_no_data_or_credentials():
    manifest=common.load(common.HERE/'qualified-runtime.json')
    assert common.sha(common.HERE/'qualified-runtime.zip')==manifest['archive_sha256']
    with zipfile.ZipFile(common.HERE/'qualified-runtime.zip') as z:
        assert set(z.namelist())==set(manifest['files'])
        assert 'src/decept_re/harness/agent.py' in z.namelist()
        assert 'inputs/tools/route_screen/tier1_emh_runtime.py' in z.namelist()
        for name in z.namelist():
            assert not name.endswith(('.env','.qcow2','.cpio.gz')) and '/data/' not in name
            assert hashlib.sha256(z.read(name)).hexdigest()==manifest['files'][name]
        assert common.sha(common.HERE/'qualified-runtime.zip')==manifest['archive_sha256']


def fixture():
    programs=[dict(program_id=f'p{i}',tier=('easy','medium','hard')[i%3],template=f'f{i%6}') for i in range(30)]
    rows=[dict(program_id=p['program_id'],episode_id=f'{i}-{m}-{c}',config_hash='f'*64) for i,p in enumerate(programs) for m in range(3) for c in range(10)]
    return programs,rows


@pytest.mark.parametrize('workers',[1,2,3,4,7,30])
def test_assignments_cover_each_cell_once_and_keep_whole_programs(workers):
    programs,rows=fixture();outputs=allocate(rows,programs,workers)
    all_ids=[eid for o in outputs for eid in o['episode_ids']]
    assert len(all_ids)==len(set(all_ids))==900
    for out in outputs:validate(out,rows)
    assert len([p for o in outputs for p in o['program_ids']])==30


def test_completed_and_interrupted_cells_are_reserved_not_replayed():
    programs,rows=fixture();owned=rows[35:37]
    ledger=dict(cells={owned[0]['episode_id']:dict(status='completed'),owned[1]['episode_id']:dict(status='infra_na')})
    outputs=allocate(rows,programs,3,ledger)
    assert sum(len(o['episode_ids']) for o in outputs)==898
    assert owned[0]['program_id'] in outputs[0]['program_ids']
    assert not {r['episode_id'] for r in owned}&{eid for o in outputs for eid in o['episode_ids']}
    changed=copy.deepcopy(outputs[0]);changed['episode_ids'].append(rows[0]['episode_id'])
    with pytest.raises(ValueError):validate(changed,rows)


def test_only_declared_host_paths_are_rebound(tmp_path,monkeypatch):
    # A small synthetic canonical config checks the path layer without private assets.
    cfg=dict(config_hash='a'*64,assets_root='old',private_controls_path='old',runtime_source_root='old',
        model_profiles=[dict(registry=dict(tokenizer_directory='old'),profile=dict(model='muse'),
            configuration_template=dict(harness=dict(max_steps=24,task_prompt='same')))],
        runtime_vm_plan=dict(environment=dict(environment=dict(guest_settings=dict(analysis=dict(original_assets='old',qemu='old',memory_mb=4096)))),
            tool_cap_amendment=dict(guest_overlays=dict(analysis=dict(path='old',payload_sha256='b'*64)))))
    (tmp_path/'CONFIGURATION.json').write_text(json.dumps(cfg))
    monkeypatch.setattr(common,'qualified_runtime',lambda:tmp_path/'runtime')
    bound=common.Context(tmp_path,tmp_path/'output',tmp_path/'QEMU path/qemu-system-x86_64.exe').configuration()
    assert cfg['model_profiles'][0]['configuration_template']==bound['model_profiles'][0]['configuration_template']
    assert bound['config_hash']==cfg['config_hash']
    assert bound['runtime_vm_plan']['environment']['environment']['guest_settings']['analysis']['memory_mb']==4096
    assert 'QEMU path' in bound['runtime_vm_plan']['environment']['environment']['guest_settings']['analysis']['qemu']


def test_code_checksums_ignore_windows_checkout_newlines_only(tmp_path):
    a=tmp_path/'a.py';b=tmp_path/'b.py';a.write_bytes(b'x=1\r\n');b.write_bytes(b'x=1\n')
    assert common.code_sha(a)==common.code_sha(b)
    b.write_bytes(b'x=2\n');assert common.code_sha(a)!=common.code_sha(b)


def test_signed_download_redirect_drops_github_credentials():
    from portable.tier1_windows.download import Redirect
    import urllib.request
    request=urllib.request.Request('https://api.github.com/repos/a/b/releases/assets/1',headers={'Authorization':'Bearer fixture'})
    next_request=Redirect().redirect_request(request,None,302,'found',{},'https://release-assets.githubusercontent.com/file?signature=fixture')
    assert not next_request.has_header('Authorization')
    with pytest.raises(ValueError):Redirect().redirect_request(request,None,302,'found',{},'https://example.com/file')
