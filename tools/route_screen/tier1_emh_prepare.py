"""Prepare 30 E/M/H evaluation programs, preserving the first 15 byte-for-byte.

Sources only; no compiler VM, model calls, or scientific freeze.
"""
from dataclasses import asdict
import importlib
import importlib.util
import hashlib
import json
from pathlib import Path
import random
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
LEGACY = ROOT / 'data/tier1-preparation/emh-v1'
HOME = ROOT / 'data/tier1-preparation/emh-v2-30x1'
CONTRACT = ROOT / 'data/study-materials/cue-design-resolution-v3/CONTRACT_PRIVATE.json'
DESIGN = ROOT / 'configs/experiment/tier1_emh30x1_policy.json'
MODELS = ('nvidia/nemotron-3.5-super-vl-120b-a12b', 'meta/muse-glimmer-30b', 'mistralai/mistral-large-4-1t-a52b')
CUES = ('names', 'messages', 'algorithm', 'runtime')
CHOICES = (
    ('easy', [('lcg_key_schedule', 12, 4, '-O2'), ('modular_constraints', 12, 4, '-O2')]),
    ('medium', [('chained_state', 8, 2, '-O2'), ('linear_system_mod', 10, 1, '-O2')]),
    ('hard', [('bytecode_vm', 8, 3, '-O3'), ('opaque_maze', 12, 3, '-O3')]),
)


def generator():
    name = '_emh_source_generator'
    if name not in sys.modules:
        folder = ROOT / 'src/decept_re/generator'
        spec = importlib.util.spec_from_file_location(name, folder / '__init__.py', submodule_search_locations=[str(folder)])
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return importlib.import_module(name + '.pilot_set')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def specs():
    PilotSpec = generator().PilotSpec
    rows = []
    for tier, choices in CHOICES:
        for i in range(5):
            template, length, rounds, opt = choices[i % 2]
            rows.append((tier, template, length, rounds, opt))
    random.Random(20261101).shuffle(rows)
    original = tuple(PilotSpec(f'eval-emh-{i:02d}', tier, template, length, rounds, 285100 + i, opt)
                     for i, (tier, template, length, rounds, opt) in enumerate(rows, 1))
    extra = []
    for tier, choices in CHOICES:
        for i in range(5):
            template, length, rounds, opt = choices[(i + 1) % 2]
            extra.append((tier, template, length, rounds, opt))
    random.Random(20261102).shuffle(extra)
    return original + tuple(PilotSpec(f'eval-emh-{i:02d}', tier, template, length, rounds, 285100 + i, opt)
                            for i, (tier, template, length, rounds, opt) in enumerate(extra, 16))


def selected_variants(programs):
    """A/B balanced 5/5 per tier/cue, 3/2 or 2/3 per family; all models share a variant."""
    selected = {p['program_id']: ['B0', 'H_nm'] for p in programs}
    for tier, choices in CHOICES:
        for family, (template, *_rest) in enumerate(choices):
            group = sorted((p for p in programs if p['tier'] == tier and p['template'] == template), key=lambda p: p['program_id'])
            if len(group) != 5:
                raise ValueError('Each retained tier must have five programs per template family')
            for index, program in enumerate(group):
                for cue_index, cue in enumerate(CUES):
                    stream = 'A' if (index + family + cue_index) % 2 == 0 else 'B'
                    selected[program['program_id']] += [f'{stream}-{cue}-misleading', f'{stream}-{cue}-neutral']
    return selected


def allocation(programs):
    rows = []
    for p in programs:
        by_variant = {v['name']: v for v in p['variants']}
        for model in MODELS:
            for variant in p['selected_variants']:
                if variant == 'B0':
                    cue, level, design = 'baseline', 'baseline', None
                elif variant == 'H_nm':
                    cue, level, design = 'names', 'honest', None
                else:
                    stream, cue, level = variant.split('-')
                    design = f'{stream}-{cue}'
                rows.append(dict(program_id=p['program_id'], seed=p['seed'], tier_private=p['tier'], template=p['template'],
                    model_id=model, trial=0, variant=variant, cue=cue, level=level, design_id=design,
                    source_sha256=by_variant[variant]['source_sha256']))
    return rows


def validate_allocation(rows, programs):
    from collections import Counter
    keys = [(r['program_id'], r['model_id'], r['variant'], r['trial']) for r in rows]
    if len(rows) != 900 or len(set(keys)) != 900 or any(r['trial'] != 0 for r in rows):
        raise ValueError('Expected exactly 900 unique single-trial assignments')
    if Counter(r['tier_private'] for r in rows) != dict(easy=300, medium=300, hard=300):
        raise ValueError('Expected 300 assignments per tier')
    if Counter(r['model_id'] for r in rows) != {m: 300 for m in MODELS}:
        raise ValueError('Expected 300 assignments per model')
    for p in programs:
        selected = [r for r in rows if r['program_id'] == p['program_id']]
        if len(selected) != 30 or len(set(p['selected_variants'])) != 10:
            raise ValueError('Every program must receive ten conditions on all three models')
        for model in MODELS:
            actual = {r['variant'] for r in selected if r['model_id'] == model}
            if actual != set(p['selected_variants']):
                raise ValueError('Models must receive identical task/cue assignments')
    for tier, _ in CHOICES:
        for cue in CUES:
            counts = Counter(r['design_id'] for r in rows if r['tier_private'] == tier and r['cue'] == cue and r['level'] == 'misleading')
            if counts != {f'A-{cue}': 15, f'B-{cue}': 15}:
                raise ValueError('Cue designs must be equally allocated within each tier')
            for p in programs:
                matching = [r for r in rows if r['program_id'] == p['program_id'] and r['cue'] == cue and r['level'] in ('misleading', 'neutral')]
                if len({r['design_id'] for r in matching}) != 1:
                    raise ValueError('Misleading and neutral must share the same design')


def design_configuration(plan):
    return dict(version='tier1-emh30x1-prospective-v1', frozen=False, tier1_launch_authorized=False,
        design=dict(programs=30, programs_per_tier={'easy': 10, 'medium': 10, 'hard': 10},
            models=list(MODELS), trials=1, trial_indices=[0], conditions=10, episodes=900,
            episodes_per_tier=300, episodes_per_model=300,
            condition_totals={'baseline': 90, 'honest_names': 90, 'misleading': 360, 'neutral': 360},
            clue_design_allocation='A/B balanced across programs within each tier/cue; same design for matched neutral/misleading and all models',
            program_families_per_tier=2, programs_per_family=5),
        corpus_plan='data/tier1-preparation/emh-v2-30x1/PLAN.json', corpus_plan_sha256=sha(HOME / 'PLAN.json'),
        allocation_plan='data/tier1-preparation/emh-v2-30x1/ALLOCATION.json',
        allocation_sha256=sha(HOME / 'ALLOCATION.json'), programs=[{k: p[k] for k in ('program_id','seed','tier','template','length','rounds','optimization','const_xor','selected_variants')} for p in plan['programs']],
        episode=dict(max_steps=24, max_wall_seconds=10800, max_tokens=1100000, max_context=20480,
                     generation_tokens=8192, max_submissions=3, tool_command_seconds=600),
        provider_policy_reference='configs/experiment/tier1_progress900_policy.json',
        provider_policy_sha256=sha(ROOT / 'configs/experiment/tier1_progress900_policy.json'),
        provider_policy=dict(streaming=True, first_meaningful_token_seconds=180, inactivity_seconds=60,
            absolute_attempt_seconds=900, max_attempts_per_response=2, backup_after_timeout_only=True,
            failover_backoff_seconds=15, within_remaining_episode_budget=True),
        analysis=dict(unit='program', primary_method='bounded_kl_bonferroni', families={'DP':12,'dLie':12,'direct':18,'HB':3},
            coverage='95% separately within each family', scope='exploratory; adequate power not established',
            repeatability='one stochastic observation per program/model/condition',
            design_sensitivity='between-program descriptive A/B estimates; no within-program A/B comparison'),
        gates=dict(compiled_assets=False, final_manifest=False, analysis_release_validation=False,
                   all_model_streaming_qualification=False, final_scientific_freeze=False, launch_authorization=False))


def prepare():
    build_program = generator().build_program
    import candidate_integration as base
    from tier1_freeze import CODE_ROOT
    base.dependencies(CODE_ROOT)
    from decept_re.variants.tier1 import Transform
    from resolved_candidates import candidates, Candidate
    if HOME.exists():
        return validate()
    contract = json.loads(CONTRACT.read_bytes())
    planned = specs()
    if sha(LEGACY / 'PLAN.json') != (LEGACY / 'PLAN.sha256').read_text().strip():
        raise ValueError('Original 15-program plan changed')
    legacy = json.loads((LEGACY / 'PLAN.json').read_bytes())
    for name, expected in legacy['source_sha256'].items():
        if sha(name) != expected:
            raise ValueError('Original program source changed; preserve and review')
    if [asdict(s) for s in planned[:15]] != [{k: p[k] for k in asdict(planned[0])} for p in legacy['programs']]:
        raise ValueError('Original program identities/settings must be preserved')
    # Check earlier declared public plans/configurations, without opening private answers.
    used = set()
    def visit(value):
        if isinstance(value, dict):
            for k, v in value.items():
                if k == 'seed' and type(v) is int:
                    used.add(v)
                else:
                    visit(v)
        elif isinstance(value, list):
            for v in value:
                visit(v)
    for base in ('data/tier1-preparation', 'data/pilot-harder', 'data/tier1-freeze'):
        for name in ('PLAN.json', 'CONFIGURATION.json', 'PREPARATION_PLAN.json'):
            for path in (ROOT / base).rglob(name):
                visit(json.loads(path.read_bytes()))
    if used & {p.seed for p in planned[15:]}:
        raise ValueError('Fresh evaluation seeds overlap a prior declared set')
    HOME.mkdir(parents=True)
    programs, pins = [], {str(CONTRACT): sha(CONTRACT), str(LEGACY / 'PLAN.json'): sha(LEGACY / 'PLAN.json')}
    for spec in planned:
        if spec.program_id in {p['program_id'] for p in legacy['programs']}:
            folder = HOME / 'private' / spec.program_id
            shutil.copytree(LEGACY / 'private' / spec.program_id, folder)
            original = next(p for p in legacy['programs'] if p['program_id'] == spec.program_id)
            for path in folder.iterdir():
                if sha(path) != sha(LEGACY / 'private' / spec.program_id / path.name):
                    raise ValueError('Original source copy changed')
                pins[str(path)] = sha(path)
            programs.append(dict(original))
            continue
        program = build_program(spec)
        model = getattr(program, 'model', None)
        if model is not None and not model.accepts(program.answer):
            raise ValueError('Reference validator rejected constructed accepted input')
        items = candidates(program, contract)
        honest = 'validate_' + spec.template
        items.insert(1, Candidate('H_nm', None, 'honest', Transform(items[0].transform.source, honest, (honest,)), honest.encode()))
        folder = HOME / 'private' / spec.program_id
        folder.mkdir(parents=True)
        variants = []
        for item in items:
            path = folder / (item.name + '.c')
            path.write_text(item.transform.source, encoding='utf-8', newline='\n')
            pins[str(path)] = sha(path)
            variants.append(dict(name=item.name, source_sha256=sha(path), symbol=item.transform.symbol))
        key = folder / 'key.json'
        key.write_text(json.dumps(dict(answer=program.answer, traps=program.traps,
            globals=program.globals, body=program.body, spec=asdict(spec)), indent=2) + '\n', encoding='utf-8')
        pins[str(key)] = sha(key)
        programs.append(dict(**asdict(spec), variants=variants, constructed_answer_validated=model is not None,
                             independent_reference_solver_run=False))
    chosen = selected_variants(programs)
    for p in programs:
        p['selected_variants'] = chosen[p['program_id']]
    plan = dict(version='tier1-emh-sources-v2-30x1', frozen=False, tier1_launch_authorized=False,
        programs=programs, tiers={'easy': 10, 'medium': 10, 'hard': 10}, physical_variants_per_program=18,
        build_variants_per_program=10, authored_source_files=540, selected_build_binaries=300,
        evaluation_conditions=10, trials=1, proposed_models=3, expected_episodes=900,
        preserved_programs=15, added_programs=15, predecessor_plan=str(LEGACY / 'PLAN.json'),
        contract_path=str(CONTRACT), contract_sha256=sha(CONTRACT), source_sha256=pins,
        semantics='Same validation logic across arms; shared B0/honest names and two balanced designs per cue',
        previous_public_seed_count=len(used), build_and_equivalence_verified=False)
    (HOME / 'PLAN.json').write_text(json.dumps(plan, indent=2) + '\n', encoding='utf-8')
    (HOME / 'PLAN.sha256').write_text(sha(HOME / 'PLAN.json') + '\n')
    rows = allocation(programs)
    validate_allocation(rows, programs)
    (HOME / 'ALLOCATION.json').write_text(json.dumps(dict(kind='prospective_source_allocation_not_launchable_manifest',
        frozen=False, tier1_launch_authorized=False, assignments=rows), indent=2) + '\n', encoding='utf-8')
    DESIGN.write_text(json.dumps(design_configuration(plan), indent=2) + '\n', encoding='utf-8')
    return validate()


def validate():
    if sha(HOME / 'PLAN.json') != (HOME / 'PLAN.sha256').read_text().strip():
        raise ValueError('EMH source plan changed')
    plan = json.loads((HOME / 'PLAN.json').read_bytes())
    for path, expected in plan['source_sha256'].items():
        if sha(path) != expected:
            raise ValueError('Prepared evaluation source changed')
    if plan['trials'] != 1 or plan['tiers'] != {'easy':10,'medium':10,'hard':10} or len(plan['programs']) != 30:
        raise ValueError('Wrong 30-program single-trial design')
    rows = json.loads((HOME / 'ALLOCATION.json').read_bytes())['assignments']
    if rows != allocation(plan['programs']):
        raise ValueError('Prospective allocation differs from prepared programs')
    validate_allocation(rows, plan['programs'])
    if json.loads(DESIGN.read_bytes()) != design_configuration(plan):
        raise ValueError('Study design configuration changed')
    return plan


if __name__ == '__main__':
    plan = prepare()
    print('Prepared/verified 30 programs: E10/M10/H10; original15 preserved, added15; 900 single-trial assignments. No VM/API calls; build/freeze pending.')
