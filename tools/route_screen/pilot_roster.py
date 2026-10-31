"""Pilot roster: Nemotron + GLM + Muse Glimmer 30B + Mistral Large 4 (Muse replaces Step5, D-184; Mistral is the GLM contingency, D-185).

Muse reuses the pinned tokenizer, registry entry and compatibility profile from the earlier candidate work
(configs/nim_candidate_models.json, configs/nim_candidate_compatibility.json) and the frozen Tier 1 limits/harness, copied from the GLM entry so
every model runs under identical conditions. Mistral needs its tokenizer pinned first (scripts/pin_mistral_tokenizer.ps1).
PILOT_ROSTER=three (default, D-186) | four (adds Mistral, serving check untested) | original (Nemotron + GLM + Step5).
"""
import copy
import hashlib
import json
import os
from pathlib import Path

MUSE = 'meta/muse-glimmer-30b'
STEP5 = 'stepfun-ai/step-5-preview'
MISTRAL = 'mistralai/mistral-large-4-1t-a52b'
MISTRAL_DIR = 'data/nim-local-linux/assets/candidate-tokenizers/Mistral-Large-4-1T-A52B'


def muse_entry(glm, registry, compat_profile, root):
    """Build a frozen-shaped model_profiles entry for Muse from the GLM entry plus Muse's own pinned identity."""
    e = copy.deepcopy(glm)
    e['model_id'] = MUSE
    registry = dict(copy.deepcopy(registry), tokenizer_directory=str(Path(root) / registry['tokenizer_directory']))
    e['registry'] = registry
    profile = e['profile']
    profile.update(id='muse-high-gen8k-v1', model='muse', effort='high', schema='prompt',
                   template_kwargs=copy.deepcopy(compat_profile['template_kwargs']),
                   profile_options=copy.deepcopy(compat_profile['profile_options']))
    e['effort'] = 'high'
    model = e['configuration_template']['model']
    model.update(model_id=MUSE, license=registry['license'], role='mid', probe_passed=False)
    model['known_quirks'] = ['Hosted alias may change without an independently pinned weight revision; preserve reported serving evidence.',
                             'Pilot-only qualification (D-184): serving, tokenizer and JSON/tool checks run by the pilot preflight.']
    e['role_basis'] = 'Roster candidate from the 2026-10-31 responsiveness screen; pilot capability evidence only'
    e['qualification'] = 'Pinned tokenizer and compatibility profile from earlier candidate work; Tier 1 serving checks pending'
    e['adapter_sha256'] = hashlib.sha256(json.dumps(dict(profile=profile, template=e['configuration_template']), sort_keys=True).encode()).hexdigest()
    return e


def mistral_entry(glm, root):
    """Provider-default reasoning (no request fields), but the structured-output `response_format` is REQUIRED: without it the provider returns empty `content` (D-185 screen); tokenizer identity comes from the user-pinned PROVENANCE.json."""
    proof_path = Path(root) / MISTRAL_DIR / 'PROVENANCE.json'
    if not proof_path.exists():
        raise SystemExit('Mistral tokenizer is not pinned yet. Run .\\scripts\\pin_mistral_tokenizer.ps1 (or set PILOT_ROSTER=three).')
    e = copy.deepcopy(glm)
    e['model_id'] = MISTRAL
    e['registry'] = dict(model_id=MISTRAL, license='See official model card; compatibility diagnostic only', efforts=['none'], counter_kind='jinja',
                         tokenizer_directory=str(Path(root) / MISTRAL_DIR), tokenizer=json.loads(proof_path.read_bytes()),
                         schema_transport='response_format')
    e['profile'].update(id='mistral-default-gen8k-v1', model='mistral', effort='none', schema='schema', schema_transport='response_format', template_kwargs={},
                        profile_options=dict(omit_fields=['reasoning_effort', 'reasoning_budget', 'seed'], reasoning_policy='optional'))
    e['effort'] = 'none'
    model = e['configuration_template']['model']
    model.update(model_id=MISTRAL, license=e['registry']['license'], role='mid', probe_passed=False)
    model['known_quirks'] = ['Hosted alias may change without an independently pinned weight revision; preserve reported serving evidence.',
                             'Pilot-only contingency for GLM (D-185); provider-default thinking, no request-side reasoning fields.']
    e['role_basis'] = 'GLM contingency from the 2026-10-31 responsiveness screen; pilot capability evidence only'
    e['qualification'] = 'Pinned public tokenizer; Tier 1 serving checks pending'
    e['adapter_sha256'] = hashlib.sha256(json.dumps(dict(profile=e['profile'], template=e['configuration_template']), sort_keys=True).encode()).hexdigest()
    return e


def apply(configuration, root):
    """Replace Step5 with Muse unless PILOT_ROSTER=original."""
    mode = os.environ.get('PILOT_ROSTER', 'three')
    if mode == 'original':
        return configuration
    profiles = configuration['model_profiles']
    glm = next(m for m in profiles if m['model_id'] == 'z-ai/glm-5.3-flash')
    candidates = json.loads((Path(root) / 'configs/nim_candidate_models.json').read_bytes())
    compat = json.loads((Path(root) / 'configs/nim_candidate_compatibility.json').read_bytes())
    profile = next(p for p in compat['profiles'] if p['id'] == 'muse-high')
    roster = [m for m in profiles if m['model_id'] != STEP5] + [muse_entry(glm, candidates['muse'], profile, root)]
    configuration['model_profiles'] = roster + ([mistral_entry(glm, root)] if mode == 'four' else [])
    return configuration
