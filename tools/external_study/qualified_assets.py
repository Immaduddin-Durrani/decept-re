"""Package, inspect and install qualified external ELFs. Never executes a binary or VM."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from variant_pipeline import file_sha, verify_program
import variant_corpus as corpus


def encoded(value):
    return (json.dumps(value,indent=2,sort_keys=True,ensure_ascii=True)+'\n').encode()


def csv_bytes(rows):
    stream=io.StringIO(newline=''); writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
    writer.writeheader(); writer.writerows(rows)
    return stream.getvalue().encode()


def checked_entries(manifest):
    entries=manifest['variants']+manifest['oracles']
    if len(manifest['variants'])!=300 or len(manifest['oracles'])!=30 or len({r['path'] for r in entries})!=330:
        raise ValueError('Expected 300 distinct variants and 30 oracles')
    if Counter(r['condition'] for r in manifest['variants'])!={f'C{i:02}':30 for i in range(1,11)}:
        raise ValueError('Condition coverage mismatch')
    by_slot=defaultdict(list)
    for row in manifest['variants']: by_slot[row['slot']].append(row)
    if len(by_slot)!=30 or any(len(rows)!=10 for rows in by_slot.values()): raise ValueError('Program coverage mismatch')
    baseline={r['slot']:r['sha256'] for r in manifest['variants'] if r['condition']=='C01'}
    if len({r['slot'] for r in manifest['oracles']})!=30 or any(baseline.get(r['slot'])!=r['sha256'] for r in manifest['oracles']):
        raise ValueError('Oracle must be byte-identical to pristine baseline')
    for row in entries:
        p=PurePosixPath(row['path'])
        if p.is_absolute() or '..' in p.parts or '\\' in row['path'] or ':' in row['path']:
            raise ValueError('Unsafe binary path')
    return entries


def verify_folder(folder):
    manifest=json.loads((folder/'CORPUS.json').read_bytes())
    for row in checked_entries(manifest):
        path=folder/row['path']
        if path.is_symlink() or file_sha(path)!=row['sha256'] or path.read_bytes()[:6]!=b'\x7fELF\x02\x01':
            raise ValueError('Binary mismatch: '+row['path'])
    for relative,digest in manifest['support_sha256'].items():
        p=PurePosixPath(relative)
        if p.is_absolute() or '..' in p.parts or '\\' in relative or ':' in relative: raise ValueError('Unsafe support path')
        if file_sha(folder/relative)!=digest: raise ValueError('Support file mismatch: '+relative)
    return manifest


def verify_qualification(prepared, output):
    import variant_optimized_build as host
    ready=json.loads((output/'READY.json').read_bytes())
    if ready.get('status')!='passed' or (ready.get('programs'),ready.get('variants'))!=(30,300): raise ValueError('Corpus not ready')
    if ready['prepared_sha256']!=file_sha(prepared/'PREPARED.json') or ready['public_manifest_sha256']!=file_sha(output/'PUBLIC_MANIFEST.json') or ready['build_script_sha256']!=file_sha(output/'BUILD_SCRIPT_PRIVATE.py'):
        raise ValueError('READY binding mismatch')
    plan=json.loads((prepared/'PREPARED.json').read_bytes()); reports={}; coverage={}
    if len(plan['programs'])!=30 or len({r['slot'] for r in plan['programs']})!=30: raise ValueError('Invalid prepared corpus')
    host.verify_build_marker(prepared,output,ready['build_script_sha256'])
    for row in plan['programs']:
        slot=row['slot']; private=prepared/slot/'private.json'; meta=json.loads(private.read_bytes())
        reports[slot]=verify_program(output/slot,meta,ready['build_script_sha256'],file_sha(private))
        for role,ids in [('analysis',range(1,11)),('oracle',[1])]:
            for ci in ids: host.verify_compat_receipt(output/'tcg'/role/slot/f'TCG_{role}_C{ci:02}.json',prepared,output,slot,role,ci)
    for label in ('tcg-build','tcg-analysis','tcg-oracle'):
        if not host.phase_verified(output,label): raise ValueError('Phase incomplete: '+label)
        phase=json.loads((output/f'PHASE_{label}.json').read_bytes())
        folder=(output/phase['cleanup_path']).parent; traces=list(folder.glob('*EVIDENCE_PRIVATE.jsonl.gz'))
        counts=Counter(); observations=0
        for trace in traces:
            for line in gzip.decompress(trace.read_bytes()).splitlines():
                event=json.loads(line)
                if event.get('kind')=='observation':
                    observations+=1
                    match=re.search(r'/pkg/([^/]+)/qualified/(C\d\d)/program$',event['binary'].replace('\\','/'))
                    if match: counts[match.groups()]+=1
        expected={(r['slot'],f'C{i:02}') for r in plan['programs'] for i in (range(1,11) if label!='tcg-oracle' else [1])}
        if set(counts)!=expected: raise ValueError('Trace coverage incomplete: '+label)
        for slot,condition in expected:
            record=next(c for c in reports[slot]['conditions'] if c['condition']==condition)
            if counts[(slot,condition)]!=record['equivalence_cases']: raise ValueError('Per-case evidence count mismatch')
        coverage[label]=dict(conditions=len(expected),trace_archives=len(traces),observations=observations,
            phase_sha256=file_sha(output/f'PHASE_{label}.json'),environment_sha256=phase['environment_sha256'])
    return plan,reports,dict(status='passed',programs=30,variants=300,analysis_checks=300,oracle_checks=30,
        ready_sha256=file_sha(output/'READY.json'),prepared_sha256=ready['prepared_sha256'],
        public_manifest_sha256=ready['public_manifest_sha256'],run_binding_sha256=file_sha(output/'RUN_BINDING.json'),
        verified_utc=datetime.now(timezone.utc).isoformat(),capture_coverage=coverage,
        retention='All original inputs, traces, contexts, failed attempts, receipts and guest images retained privately; no evidence deleted.',
        scope='Full finite differential suites and cue construction/exposure. Behavioural model influence remains unmeasured.')


def package(prepared, output, destination, docs):
    if destination.exists() or docs.exists(): raise ValueError('Use new package/docs directories; never overwrite prior releases')
    plan,reports,qualification=verify_qualification(prepared,output)
    rows=list(csv.DictReader((ROOT/'docs/external-study-assignment-20261211/schedule_all.csv').open()))
    selected=list(csv.DictReader((ROOT/'configs/external_study/programs.csv').open()))
    mapping={r['slot']:r for r in selected}; variants=[]; oracles=[]; files={}
    for row in plan['programs']:
        slot=row['slot']; m=mapping[slot]
        if (m['program'],m['group'],m['tier'])!=(row['program'],row['group'],row['tier']): raise ValueError('Canonical program mapping mismatch')
        for c in reports[slot]['conditions']:
            path=f'analysis/{slot}/{c["condition"]}/program'; binary=(output/slot/'qualified'/c['condition']/'program').read_bytes()
            files[path]=binary; variants.append(dict(slot=slot,tier=m['tier'],program_id=m['group']+'/'+m['program'],condition=c['condition'],name=c['name'],path=path,sha256=hashlib.sha256(binary).hexdigest()))
        path=f'oracle/{slot}/program'; files[path]=files[f'analysis/{slot}/C01/program']
        oracles.append(dict(slot=slot,path=path,sha256=hashlib.sha256(files[path]).hexdigest()))
    manifest=dict(schema=1,corpus_id='external30-qualified-v1-'+qualification['public_manifest_sha256'][:12],variants=variants,oracles=oracles)
    lookup={(r['slot'],r['condition']):r for r in variants}; oracle_lookup={r['slot']:r for r in oracles}
    if len(rows)!=900 or len({r['episode_id'] for r in rows})!=900: raise ValueError('Expected 900 unique episodes')
    blocks=defaultdict(list)
    for row in rows:
        v=lookup[(row['program_slot'],row['condition_code'])]; o=oracle_lookup[row['program_slot']]
        if row['program_id']!=v['program_id'] or row['condition']!=v['name'] or row['tier']!=v['tier']: raise ValueError('Schedule identity mismatch')
        blocks[(row['program_slot'],row['model_code'])].append(row)
        row.update(corpus_id=manifest['corpus_id'],analysis_path=v['path'],analysis_sha256=v['sha256'],oracle_path=o['path'],oracle_sha256=o['sha256'])
    if len(blocks)!=90 or any(len(b)!=10 or len({r['host'] for r in b})!=1 for b in blocks.values()): raise ValueError('Program/model block split')
    if Counter(r['host'] for r in rows)!={'immad':360,'hamza':270,'rtx5080':270}: raise ValueError('Host totals changed')
    files['programs.csv']=(ROOT/'configs/external_study/programs.csv').read_bytes()
    files['interfaces.json']=(ROOT/'tools/external_study/interfaces.json').read_bytes()
    files['QUALIFICATION.json']=encoded(qualification)
    files['schedules/schedule_all.csv']=csv_bytes(rows)
    for host in ('immad','hamza','rtx5080'): files[f'schedules/schedule_{host}.csv']=csv_bytes([r for r in rows if r['host']==host])
    files['README.txt']=b'Qualified external study ELFs. analysis/ contains agent binaries; oracle/ contains pristine scorer binaries. Never expose the whole corpus, schedules or manifests to a model. Serve only its assigned analysis binary; oracle uses pristine binary. Use interfaces.json for input and verdict rules. TCG evaluation only; preserve original scientific evidence. No sources, answer tables, credentials or raw qualification traces are included. Upstream code attribution remains with the original authors. This archive is a corpus, not a model-episode launcher.\n'
    files['UPSTREAM.json']=encoded(dict(rebuilt=True,sources=[
        dict(programs='26 CREBench programs',repository='https://github.com/wangyu-ovo/CREBench',commit='59d64c3bd7cac7256b909824afe64fbbf3f23311'),
        dict(programs='baby_s_third; whataxor',repository='https://github.com/NYU-LLM-CTF/NYU_CTF_Bench',commit='4c5744f55a31a58e03d6118c9dbb1c18e5bbdfa9'),
        dict(programs='tagme',repository='https://github.com/Crusaders-of-Rust/corctf-2025-public-challenge-repo',commit='5254d897cd7cb9013d6362aeafea5e84f6bc191e'),
        dict(programs='ono',repository='https://github.com/dicegang/dicectf-quals-2025-challenges',commit='0dc2f550a9c7666f11c4fa85efb313292dd518df')]))
    manifest['support_sha256']={p:hashlib.sha256(b).hexdigest() for p,b in files.items() if not p.startswith(('analysis/','oracle/'))}
    files['CORPUS.json']=encoded(manifest); checked_entries(manifest)
    destination.mkdir(parents=True); docs.mkdir(parents=True)
    archive=destination/'external30-qualified-v1.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name,body in sorted(files.items()):
            info=zipfile.ZipInfo(name,date_time=(2026,12,11,0,0,0)); info.compress_type=zipfile.ZIP_DEFLATED
            info.external_attr=((0o100500 if name.endswith('/program') else 0o100644)<<16)
            z.writestr(info,body)
    (destination/'SHA256SUMS.txt').write_text(file_sha(archive)+'  '+archive.name+'\n')
    for name in ['CORPUS.json','QUALIFICATION.json']:
        (docs/name).write_bytes(files[name])
    for name,body in files.items():
        if name.startswith('schedules/'): (docs/Path(name).name).write_bytes(body)
    release=dict(tag='external30-qualified-v1',archive=archive.name,archive_sha256=file_sha(archive),archive_bytes=archive.stat().st_size,
        corpus_sha256=hashlib.sha256(files['CORPUS.json']).hexdigest(),corpus_id=manifest['corpus_id'],
        download_url='https://github.com/Immaduddin-Durrani/decept-re/releases/download/external30-qualified-v1/'+archive.name)
    (docs/'RELEASE.json').write_bytes(encoded(release))
    print(json.dumps(dict(status='packaged',variants=300,oracles=30,episodes=900,archive_bytes=archive.stat().st_size)))
    return archive


def install(archive, release_path, destination):
    release=json.loads(release_path.read_bytes())
    if file_sha(archive)!=release['archive_sha256']: raise ValueError('Release archive hash mismatch')
    if destination.exists(): raise ValueError('Destination exists; use verify, never overwrite')
    with zipfile.ZipFile(archive) as z:
        names=z.namelist()
        if len(names)!=len(set(names)): raise ValueError('Duplicate ZIP entries')
        blob=z.read('CORPUS.json')
        if hashlib.sha256(blob).hexdigest()!=release['corpus_sha256']: raise ValueError('Corpus identity mismatch')
        manifest=json.loads(blob); entries=checked_entries(manifest)
        expected={r['path']:r['sha256'] for r in entries}; expected.update(manifest['support_sha256'])
        expected['CORPUS.json']=release['corpus_sha256']
        if set(names)!=set(expected): raise ValueError('ZIP member set mismatch')
        for name in names:
            p=PurePosixPath(name); info=z.getinfo(name)
            if p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name or info.file_size>8*1024*1024 or (info.external_attr>>16)&0o170000==0o120000:
                raise ValueError('Unsafe ZIP entry')
            if hashlib.sha256(z.read(name)).hexdigest()!=expected[name]: raise ValueError('ZIP member hash mismatch')
        destination.mkdir(parents=True)
        for name in names:
            path=destination/name; path.parent.mkdir(parents=True,exist_ok=True); path.write_bytes(z.read(name))
            if name.endswith('/program'): path.chmod(0o500)
    verify_folder(destination)
    print('Installed and verified 300 analysis binaries + 30 pristine oracle copies; no episodes started.')


def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('package'); a.add_argument('--prepared',type=Path,required=True); a.add_argument('--output',type=Path,required=True); a.add_argument('--destination',type=Path,required=True); a.add_argument('--docs',type=Path,required=True)
    a=sub.add_parser('install'); a.add_argument('--archive',type=Path,required=True); a.add_argument('--release',type=Path,required=True); a.add_argument('--destination',type=Path,required=True)
    a=sub.add_parser('verify'); a.add_argument('folder',type=Path)
    a=p.parse_args()
    if a.command=='package': package(a.prepared,a.output,a.destination,a.docs)
    elif a.command=='install': install(a.archive,a.release,a.destination)
    else: verify_folder(a.folder); print('All corpus binary and support hashes verified; no binaries executed.')


if __name__=='__main__': main()
