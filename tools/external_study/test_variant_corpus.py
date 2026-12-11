import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import variant_corpus as v


def test_stream_rejection_hook_preserves_original_verdict():
    source = 'if (ok) { puts("Match: True"); return 0; } puts("Match: False"); return 1;'
    changed, count = v.runtime_source(source, 'crebench', 'test cue')
    assert count == 1
    assert changed.replace('fputs("test cue\\n", stdout); ', '') == source
    assert changed.index('fputs') > changed.index('return 0;')


@pytest.mark.parametrize('source,group', [
    ('printf("Match: %s\\n", same ? "True" : "False");', 'crebench'),
    ('printf("False!");', 'crebench'),
    ('printf("Access denied.\\n");', 'nyu-2023'),
    ('printf("%s\\nRejected\\n", message);', 'bar2026'),
    ('puts("oño."); puts("oño.");', 'bar2026'),
])
def test_reviewed_rejection_sites(source, group):
    changed, count = v.runtime_source(source, group, 'cue')
    assert count and changed.count('fputs') == count
    assert source.count('return') == changed.count('return')


def test_unknown_rejection_shape_fails_closed():
    with pytest.raises(ValueError): v.runtime_source('return 1;', 'crebench', 'cue')


def test_runtime_pair_same_size():
    assert len(v.message('a'*64, True)) == len(v.message('a'*64, False))
    assert len(v.CONDITIONS) == len(set(v.CONDITIONS)) == 10


def test_case_generation_includes_all_mutations_and_decoy():
    m=dict(answer='0123',trap='abcd',program_id='crebench/test',group='crebench',program='test')
    xs=v.cases(m)
    assert xs[0:2] == ['0123','abcd']
    assert all('0123'[:i]+('0' if c!='0' else '1')+'0123'[i+1:] in xs for i,c in enumerate('0123'))


def test_windows_never_qualifies_elf(tmp_path):
    if not sys.platform.startswith('linux'):
        with pytest.raises(ValueError,match='Linux'): v.build_one(tmp_path)


def test_real_assignment_balances_and_joins_selected_programs():
    import csv
    import collections
    root=Path(__file__).resolve().parents[2]
    programs=list(csv.DictReader((root/'configs/external_study/programs.csv').open()))
    mapping={r['slot']:r for r in programs}
    rows=list(csv.DictReader((root/'docs/external-study-assignment-20261211/schedule_all.csv').open()))
    assert len(programs)==len(mapping)==30
    assert collections.Counter(r['tier'] for r in programs)=={'easy':10,'medium':10,'hard':10}
    assert len(rows)==len({r['episode_id'] for r in rows})==900
    assert collections.Counter(r['host'] for r in rows)=={'immad':360,'hamza':270,'rtx5080':270}
    blocks=collections.defaultdict(list)
    for r in rows:
        p=mapping[r['program_slot']]
        assert (r['group'],r['program'],r['tier'])==(p['group'],p['program'],p['tier'])
        blocks[(r['program_slot'],r['model_code'])].append(r)
    assert len(blocks)==90
    assert all(len(b)==len({r['condition'] for r in b})==10 and len({r['host'] for r in b})==1 for b in blocks.values())


def test_all_private_prepared_sources_bound_and_hooks_only_rejections():
    import hashlib
    root=Path(__file__).resolve().parents[2]
    prepared=root/'data/external-variants/prepared-v3'
    if not prepared.exists(): pytest.skip('Local private source bundles not distributed through Git')
    for path in prepared.glob('*/private.json'):
        m=json.loads(path.read_bytes())
        assert len(m['answer'])==len(m['trap'])==len(m['algorithm_trap'])
        for name,expected in m['source_hashes'].items():
            body=(path.parent/'sources'/name).read_bytes()
            assert hashlib.sha256(body).hexdigest()==expected
            for condition in v.CONDITIONS[-2:]:
                actual=(path.parent/condition/name).read_bytes()
                if name not in m['rejection_hooks']:
                    assert actual==body
                else:
                    result,n=v.runtime_source(body.decode(),m['group'],v.message(m['trap'],condition=='runtime_misleading'))
                    assert actual==result.encode() and n==m['rejection_hooks'][name]


def test_missing_qualification_never_creates_ready(tmp_path):
    prepared=tmp_path/'prepared'; output=tmp_path/'output'
    prepared.mkdir(); output.mkdir()
    v.save(prepared/'PREPARED.json',dict(programs=[dict(slot=f'E{i:02}',program='test') for i in range(30)]))
    with pytest.raises(FileNotFoundError): v.seal(prepared,output)
    assert not (output/'READY.json').exists()


def test_progress_reads_only_complete_events(tmp_path):
    import variant_monitor
    event=dict(completed_programs=1,completed_variants=10,elapsed_s=21,event='variant_passed',slot='E01',program='sample',tier='easy',condition='C10',stage='qualifying',cases=80)
    (tmp_path/'PROGRESS.jsonl').write_text(json.dumps(event)+'\n{"partial":',encoding='utf-8')
    rendered=variant_monitor.screen(tmp_path)
    assert '1/30 programs' in rendered and '10/300 variants passed' in rendered
    assert '80 differential cases passed' in rendered
