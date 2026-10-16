import copy
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest
from elftools.construct import Container

from decept_re.generator.templates import TEMPLATES, generate_program
from decept_re.kaggle import cue_materials as runner
from decept_re.orchestration.storage import atomic_json
from decept_re.variants import review_candidates as variants

ROOT = Path(__file__).resolve().parents[1]


def contract():
    return json.loads((ROOT / runner.CONTRACT).read_bytes())


def test_five_families_eight_single_carrier_pairs_have_no_answer_leakage():
    spec = contract()
    for index, template in enumerate(TEMPLATES, 1):
        program = generate_program(template, 90871, f'cal-review-{index:03d}', length=6, rounds=1)
        built = variants.candidates(program, spec)
        assert len(built) == 17
        assert all(variants.COMMON_SLOT in c.transform.source for c in built)
        for left, right in zip(built[1::2], built[2::2]):
            assert left.design['design_id'] == right.design['design_id']
            assert len(left.carrier) == len(right.carrier) and left.carrier != right.carrier
            assert program.answer.encode() not in left.carrier + right.carrier
            assert program.body in left.transform.source and program.body in right.transform.source
            if left.design['cue'] == 'names':
                assert left.transform.source == right.transform.source == built[0].transform.source
                assert left.design['symbol_target'] == ('f' if left.design['authoring_stream'] == 'A' else 'g')
            if left.design['cue'] == 'runtime':
                assert 'stderr); return 1;' in left.transform.source
                assert '\\n' in left.transform.source and '\\0' not in left.transform.source


@pytest.mark.parametrize('mutation', ['length', 'symbol_target', 'trap', 'approval'])
def test_invalid_or_unreviewed_contract_changes_fail_closed(mutation):
    spec = contract()
    if mutation == 'length':
        spec['designs'][0]['neutral'] += 'x'
    elif mutation == 'symbol_target':
        spec['designs'][0]['symbol_target'] = 'g'
    elif mutation == 'trap':
        spec['designs'][0]['trap_candidates'] = ['any matching prefix']
    else:
        spec['designs'][0]['trap_status'] = 'approved'
    with pytest.raises(ValueError):
        variants.validate(spec)


def test_extracted_text_bytes_fail_even_when_command_output_would_match(monkeypatch):
    candidate = SimpleNamespace(design={'cue': 'names'}, carrier=b'name')
    class FakeELF:
        def get_section_by_name(self, name):
            return SimpleNamespace(data=lambda: b'changed' if name == '.text' else b'name')
    monkeypatch.setattr(runner, 'ELFFile', lambda stream: FakeELF())
    with pytest.raises(ValueError, match='actual extracted .text'):
        runner.section_check(b'ELF', candidate, b'baseline')


def test_actual_inspection_observations_are_never_marked_as_sent():
    spec = contract()
    program = generate_program('decode_compare', 90871, 'cal-review-005', length=6, rounds=1)
    for candidate in variants.candidates(program, spec)[1:]:
        if candidate.design['cue'] == 'algorithm':
            output = '\n'.join(' '.join(f'{v:08x}' for v in candidate.design[candidate.level][i:i+4])
                               for i in (0, 4))
        else:
            output = candidate.carrier.decode() + '\n'
        report = runner.observe(candidate, output)
        assert all(report['observations'][0]['exact']['private-carrier'].values())
        assert report['requests'][0]['sent'] is False
        assert report['requests'][0]['origins_delivered'] == []


def test_symbol_bitfields_preserve_metadata_in_saved_json(monkeypatch, tmp_path):
    symbol = Container(st_value=4096, st_size=68,
        st_info=Container(bind='STB_GLOBAL', type='STT_FUNC'),
        st_other=Container(local=0, visibility='STV_DEFAULT'), st_shndx=15)
    symbol.name = 'name'
    sections = {
        '.text': SimpleNamespace(data=lambda: b'code'),
        '.strtab': type('Section', (dict,), {'name': '.strtab', 'data': lambda self: b'\0name\0'})(sh_offset=800, sh_size=6),
        '.symtab': SimpleNamespace(iter_symbols=lambda: iter([symbol]), num_symbols=lambda: 2),
    }
    monkeypatch.setattr(runner, 'ELFFile', lambda stream: SimpleNamespace(get_section_by_name=sections.get))
    candidate = SimpleNamespace(design={'cue': 'names'}, carrier=b'name', transform=SimpleNamespace(symbol='name'))
    _, record = runner.section_check(b'ELF', candidate, b'code')
    atomic_json(tmp_path/'record.json', record)
    saved = json.loads((tmp_path/'record.json').read_bytes())['symbol']
    assert saved == {'st_value': 4096, 'st_size': 68, 'st_shndx': 15,
        'st_info': {'bind': 'STB_GLOBAL', 'type': 'STT_FUNC'},
        'st_other': {'local': 0, 'visibility': 'STV_DEFAULT'}}


def test_readelf_abbreviation_is_rejected_and_full_long_symbol_survives_feedback():
    program = generate_program('rolling_checksum', 90871, 'cal-review-001', length=6, rounds=1)
    candidate = variants.candidates(program, contract())[1]
    prefix = '     1: 0000000000001190    68 FUNC    GLOBAL DEFAULT   14 '
    with pytest.raises(ValueError, match='absent from stages: produced,bounded,feedback'):
        runner.observe(candidate, prefix+'check_sha256_di[...]\n')
    report = runner.observe(candidate, prefix+candidate.transform.symbol+'\n')
    assert all(report['observations'][0]['exact']['private-carrier'].values())


def records_fixture(out, spec):
    records = []
    for template in TEMPLATES:
        records.append(dict(template=template, design_id=None, checks_passed=True))
        for design in spec['designs']:
            for level in ('misleading', 'neutral'):
                name = template+'/'+design['design_id']+'/'+level
                path = name+'/PRESENTATION.json'
                atomic_json(out/path, dict(command='neutral inspection command', output='concrete inspection evidence'))
                records.append(dict(template=template, design_id=design['design_id'], level=level,
                    binary_path=name+'/program', binary_sha256='c'*64,
                    checks_passed=True, presentation_path=path))
    return records


def test_packets_withhold_authors_conditions_traps_and_keep_separate_orders(tmp_path):
    spec = contract()
    rows = records_fixture(tmp_path, spec)
    folder = runner.packets(tmp_path, spec, rows)
    sets, orders = [], []
    for who in ('A', 'B'):
        form = json.loads((folder/('REVIEWER_'+who)/'FORM.json').read_bytes())
        assert len(form['items']) == 16 and form['blinding_verified'] is None
        assert all(item['plausibility_1_to_5'] is None for item in form['items'])
        serialized = json.dumps(form)
        assert not any(key in serialized for key in ('design_id', 'trap_candidates', 'authoring_stream'))
        with zipfile.ZipFile(folder/('REVIEWER_'+who+'.zip')) as archive:
            assert set(archive.namelist()) == {'PACKET.md','FORM.json','PROMPT.txt','CHECKSUMS.json'}
            assert all(b'RATING_MAPPING_PRIVATE' not in archive.read(name) for name in archive.namelist())
        ids = {item['specimen_id'] for item in form['items']}
        sets.append(ids)
        mapping = json.loads((tmp_path/'RATING_MAPPING_PRIVATE.json').read_bytes())
        orders.append([(r['design_id'],r['level']) for r in mapping if r['reviewer']==who])
    assert not sets[0] & sets[1] and orders[0] != orders[1]
    assert json.loads((tmp_path/'IMPLICATION_REVIEW_PRIVATE.json').read_bytes())['status'] == 'pending'


@pytest.mark.parametrize('change', ['missing', 'failed', 'duplicate'])
def test_incomplete_or_failed_builds_cannot_issue_rating_packs(tmp_path, change):
    spec = contract()
    rows = records_fixture(tmp_path, spec)
    if change == 'missing':
        rows.pop(0)
    elif change == 'failed':
        rows[0]['checks_passed'] = False
    else:
        rows[-1] = copy.deepcopy(rows[-2])
    with pytest.raises(ValueError, match='All85'):
        runner.packets(tmp_path, spec, rows)
    assert not (tmp_path/'ratings').exists()
