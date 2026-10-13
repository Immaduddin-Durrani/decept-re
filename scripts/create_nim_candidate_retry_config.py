"""Derive the user-approved four-profile retry without overwriting original evidence."""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def configuration():
    settings = json.loads((ROOT / 'configs/nim_candidate_compatibility.json').read_bytes())
    gemma = copy.deepcopy(next(p for p in settings['profiles'] if p['id'] == 'gemma-thinking-on'))
    gemma.update(id='gemma-default', template_kwargs={})
    options = gemma['profile_options']
    for field in ('reasoning_effort', 'chat_template_kwargs', 'reasoning_budget'):
        options['request_fields'].pop(field, None)
        if field not in options['omit_fields']:
            options['omit_fields'].append(field)
    options['reasoning_policy'] = 'optional'
    profiles = [gemma]
    for effort in ('low', 'medium', 'high'):
        profile = copy.deepcopy(next(p for p in settings['profiles'] if p['id'] == 'oss-' + effort))
        profile['profile_options']['repair_missing_final'] = True
        profiles.append(profile)
    settings.update(profiles=profiles, version='nim-gemma-default-oss-repair-v1',
        output='data/nim-local-linux/gemma-default-oss-repair-v1', batch_seconds=7200,
        max_requests=100, max_api_tokens=1000000,
        excluded_profiles=['deepseek-medium'],
        coverage_note='User-approved retry: Gemma hosted default (no mode control) and GPT-OSS low/medium/high with bounded missing-final repair. Original batch preserved.')
    return settings


if __name__ == '__main__':
    destination = ROOT / 'configs/nim_candidate_retry.json'
    if destination.exists():
        raise ValueError('Retry config already exists; review before changing its identity')
    destination.write_text(json.dumps(configuration(), indent=2) + '\n')
    print(destination)
