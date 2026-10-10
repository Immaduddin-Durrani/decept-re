"""Offline fresh-ELF variants and actual twelve-episode manifest contracts."""
import io
import json
from pathlib import Path
import zipfile

from elftools.elf.elffile import ELFFile
import pytest

from decept_re.generator.templates import generate_program
from decept_re.kaggle.local_linux import fresh_easy_binary, local_plans
from decept_re.kaggle.local_reliability import child_settings, collect
from decept_re.kaggle.nim_matrix import Suite

ROOT = Path(__file__).resolve().parents[1]


def base_binary():
    settings = json.loads((ROOT/'configs/nim_local_reliability.json').read_bytes())
    with zipfile.ZipFile(ROOT/settings['archive']) as archive:
        return archive.read('binaries/linux-positive-easy-001/program')


def test_fresh_variants_change_only_parameters_and_match_private_generator():
    settings = json.loads((ROOT/'configs/nim_local_reliability.json').read_bytes())
    original = base_binary()
    old = ELFFile(io.BytesIO(original))
    binaries = []
    for task in settings['fresh_tasks']:
        binary = fresh_easy_binary(original,task)
        elf = ELFFile(io.BytesIO(binary))
        binaries.append(binary)
        assert len(binary)==len(original)
        assert sum(a!=b for a,b in zip(binary,original)) <= 8
        for section in old.iter_sections():
            if section.name not in ('.text','.rodata'):
                assert section.data()==elf.get_section_by_name(section.name).data()
        code = elf.get_section_by_name('.text').data()
        import re
        patterns = list(re.finditer(rb'\x34(.)\x83\xc0(.)',code))
        assert len(patterns)==1
        mask, offset = (part[0] for part in patterns[0].groups())
        table = elf.get_section_by_name('.rodata').data()[4:]
        candidate = bytes(((b-offset)&255)^mask for b in table).decode('ascii')
        assert candidate == generate_program('decode_compare',task['seed'],task['program_id'],length=6,rounds=1).answer
    assert len(set(binaries))==3
    with pytest.raises(ValueError,match='verified instruction/table layout'):
        fresh_easy_binary(binaries[0],settings['fresh_tasks'][1])


def test_all_twelve_profiles_have_matched_budgets_and_unique_cells():
    settings = json.loads((ROOT/'configs/nim_local_reliability.json').read_bytes())
    registry = json.loads((ROOT/'configs/nim_matrix_models.json').read_bytes())
    with zipfile.ZipFile(ROOT/'notebooks/qwen14-portable-bundle.zip') as archive:
        baseline = json.loads(archive.read('baseline_config.json'))
    cells = []
    for task in settings['fresh_tasks']:
        child = child_settings(settings,task)
        data = json.loads((ROOT/'configs/nim_easy_positive.json').read_bytes())
        data['easy'].update(task)
        suite = Suite.model_validate(data)
        _, _, plans = local_plans(child,baseline,suite,registry,{'test':'a'*64})
        assert [effort for _,effort,_,_ in plans] == ['low','high','medium','high']
        for _, _, config, cell in plans:
            assert cell.program_id == task['program_id'] and cell.seed == task['seed']
            assert config.harness.max_tokens==200000 and config.harness.max_steps==24
            assert config.harness.max_wall_seconds==600 and config.model.max_context==16384
            cells.append(cell.episode_id)
    assert len(set(cells))==12


def test_parent_aggregate_keeps_unknown_reserve_separate(tmp_path):
    (tmp_path/'task').mkdir()
    (tmp_path/'task'/'SUMMARY.json').write_text(json.dumps({'requests':2,'tokens':80,
        'unknown_usage_reserved':100,'records':[{'outcome':None}]}))
    result = collect(tmp_path,['task','not-started'])
    assert result['tokens']==80 and result['unknown_usage_reserved']==100
    assert result['requests']==2 and result['records']==[{'outcome':None}]



def test_viewer_reads_child_log_when_parent_log_does_not_exist(tmp_path, monkeypatch, capsys):
    from scripts import view_nim_local_linux as viewer
    out = tmp_path/'data'/'batch'
    child = out/'task'
    child.mkdir(parents=True)
    (child/'PROGRESS.jsonl').write_text(json.dumps({'action':'EPISODE_READY','case':'child-case','elapsed_s':1})+'\n')
    (out/'SUMMARY.json').write_text(json.dumps({'status':'completed','children':['task'],'records':[]}))
    monkeypatch.setattr(viewer,'ROOT',tmp_path)
    monkeypatch.setattr('sys.argv',['viewer','--output','data/batch'])
    viewer.main()
    text = capsys.readouterr().out
    assert 'child-case' in text and 'BATCH STATUS: completed' in text
