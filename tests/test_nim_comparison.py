import json
from types import SimpleNamespace
import time

import pytest

from scripts.nim_b0_client import NimClient
from decept_re.llm.local import ModelUnavailable
from decept_re.schemas import Message


def test_ultra_unreported_reasoning_subset_is_opt_in_and_never_estimated(monkeypatch):
    body = {'usage':{'prompt_tokens':30, 'completion_tokens':52, 'total_tokens':82},
            'choices':[{'finish_reason':'stop','message':{
                'reasoning_content':'Check the public evidence first.',
                'content':'{"calls":[{"name":"shell","arguments":{"command":"printf probe"}}]}'}}]}
    class Response:
        status, headers = 200, {}
        def __enter__(self):
            return self
        def __exit__(self, *_):
            pass
        def read(self, _):
            return json.dumps(body).encode()
    monkeypatch.setattr('urllib.request.urlopen', lambda *a, **k:Response())
    model = SimpleNamespace(model_id='ultra', temperature=1., top_p=.95, max_context=16384)
    messages = [Message(role='user', content='Return a shell call.')]
    saved = {}
    default = NimClient('test-key', model, saved.__setitem__, lambda *a, **k:None,
                        time.monotonic()+60, effort='medium', reasoning_budget=None)
    with pytest.raises(ModelUnavailable, match='Reasoning usage missing'):
        default.complete(messages, seed=1, timeout=30, remaining_tokens=200000)
    explicit = NimClient('test-key', model, saved.__setitem__, lambda *a, **k:None,
                        time.monotonic()+60, effort='medium', reasoning_budget=None,
                        require_reasoning_usage=False)
    response = explicit.complete(messages, seed=1, timeout=30, remaining_tokens=200000)
    assert not response.malformed and explicit.reasoning_observed
    assert explicit.total_tokens == 82 and explicit.reasoning_tokens == 0
    assert 'reasoning_budget' not in saved['api/001-probes-request.json']['payload']
    assert saved['api/001-probes-reasoning-audit.json']['reasoning_tokens'] is None


def test_compact_viewer_bounds_actions_and_evidence(tmp_path, capsys):
    from scripts.view_nim_local_linux import render
    step = {'step':1,'tokens_in':100,'tokens_out':50,'messages':[
        {'role':'assistant','content':json.dumps({'calls':[{'arguments':{'command':'x'*8000}}]})},
        {'role':'tool','content':json.dumps({'output':'long line\n'*5000,'returncode':0,'timed_out':False})}]}
    path = tmp_path/'step.json'
    path.write_text(json.dumps(step))
    render({'action':'STEP_FINISHED','case':'test','elapsed_s':1,'file':'step.json',
            'tokens_remaining':199850}, tmp_path, False, compact=True)
    displayed = capsys.readouterr().out
    assert len(displayed.splitlines()) <= 8 and len(displayed) < 1200
    assert 'Action:' in displayed and 'Evidence:' in displayed and 'Full step:' in displayed


@pytest.mark.parametrize('filename,efforts', [('nim_local_comparison.json',['low','low','medium','high']),
                                             ('nim_local_super_10min.json',['low','low'])])
def test_actual_local_comparison_profiles_construct_before_api_calls(filename, efforts):
    from pathlib import Path
    import zipfile
    from decept_re.kaggle.local_linux import local_plans
    from decept_re.kaggle.nim_matrix import Suite
    root = Path(__file__).resolve().parents[1]
    settings = json.loads((root/'configs'/filename).read_bytes())
    registry = json.loads((root/'configs/nim_matrix_models.json').read_bytes())
    suite = Suite.model_validate(json.loads((root/'configs/nim_easy_positive.json').read_bytes()))
    with zipfile.ZipFile(root/'notebooks/qwen14-portable-bundle.zip') as archive:
        baseline = json.loads(archive.read('baseline_config.json'))
    _, _, plans = local_plans(settings, baseline, suite, registry, {'test':'a'*64})
    assert [effort for _, effort, _, _ in plans] == efforts
    assert len({cell.episode_id for _, _, _, cell in plans}) == len(efforts)
    assert {config.harness.max_tokens for _, _, config, _ in plans} == {200000}
    assert {config.model.max_context for _, _, config, _ in plans} == {16384}
    settings['profiles'][0]['effort'] = 'medium'
    with pytest.raises(ValueError, match='Unsupported model reasoning effort'):
        local_plans(settings, baseline, suite, registry, {'test':'a'*64})
