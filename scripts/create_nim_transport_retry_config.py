"""Separate user-approved streaming/native-tool diagnostics; preserve old runs."""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def configuration():
    import sys
    sys.path.insert(0,str(ROOT/'src'))
    from nim_b0_client import NATIVE_COMMAND_TOOL
    settings = json.loads((ROOT/'configs/nim_candidate_retry.json').read_bytes())
    settings = copy.deepcopy(settings)
    gemma = settings['profiles'][0]
    gemma['id'] = 'gemma-default-stream'
    gemma['profile_options'].update(streaming=True,stream_control=True)
    for profile in settings['profiles'][1:]:
        profile['id'] += '-native'
        profile['effort'] = profile['template_kwargs']['reasoning_effort']
        profile['profile_options'].update(native_tools=True,preserve_reasoning=True)
        # Exact native tool definitions must enter pinned template token admission.
        profile['template_kwargs']['tools'] = [copy.deepcopy(NATIVE_COMMAND_TOOL)]
    settings.update(version='nim-gemma-stream-oss-native-v1',
        output='data/nim-local-linux/gemma-stream-oss-native-v1',
        coverage_note='Separate transport diagnostics: Gemma default streamed control then unchanged rich-task prompt; GPT-OSS low/medium/high native shell calls with exact call-ID history. No reasoning commands executed; not paper results.')
    return settings


if __name__=='__main__':
    path = ROOT/'configs/nim_transport_retry.json'
    if path.exists():
        raise ValueError('Transport retry config already exists; preserve its identity')
    path.write_text(json.dumps(configuration(),indent=2)+'\n')
    print(path)
