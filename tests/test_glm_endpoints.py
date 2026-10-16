import copy
import json
from types import SimpleNamespace

import pytest

from scripts import check_glm_endpoints as check
from decept_re.orchestration.storage import atomic_json


@pytest.mark.parametrize('usage', [None, {}, {'prompt_tokens':True,'completion_tokens':1},
    {'prompt_tokens':10,'completion_tokens':2,'completion_tokens_details':{'reasoning_tokens':3}}])
def test_missing_invalid_usage_keeps_full_unknown_reserve(usage):
    before=dict(requests=87,tokens=396037,reasoning=42659,unknown_usage_reserved=163840)
    assert check.settle(before,usage) is None
    assert before['unknown_usage_reserved']==163840


def test_reported_usage_settles_once_without_double_counting_reasoning():
    before=dict(requests=87,tokens=396037,reasoning=42659,unknown_usage_reserved=163840)
    after=check.settle(before,dict(prompt_tokens=100,completion_tokens=40,
        completion_tokens_details={'reasoning_tokens':30}))
    assert after==dict(requests=87,tokens=396177,reasoning=42689,unknown_usage_reserved=147456)


@pytest.mark.parametrize('first_fails',[False,True])
def test_both_models_are_checked_and_only_flash_gets_tokenizer_history_gate(tmp_path,monkeypatch,first_fails):
    root,parent,out=tmp_path,tmp_path/'parent',tmp_path/'diagnostic'
    parent.mkdir()
    (root/'configs').mkdir()
    atomic_json(parent/'SHARED_API_LEDGER.json',dict(requests=86,tokens=396037,
        reasoning=42659,unknown_usage_reserved=147456))
    atomic_json(parent/'RUN_CLOCK.json',dict(elapsed_s=4167.23,hard_cap_s=10800))
    atomic_json(root/'configs/nim_candidate_models.json',{'glm':{}})
    profile=dict(id='glm-low',template_kwargs={},profile_options={'request_fields':{
        'reasoning_effort':'low','chat_template_kwargs':{'clear_thinking':True}}})
    atomic_json(root/'configs/nim_candidate_compatibility.json',{'profiles':[profile]})
    monkeypatch.setattr(check,'ROOT',root)
    monkeypatch.setattr(check,'PARENT',parent)
    monkeypatch.setattr(check,'OUT',out)
    monkeypatch.setattr(check.recovery,'original_evidence',lambda *a:{})
    monkeypatch.setattr(check.recovery,'sources',lambda *a:{})
    monkeypatch.setattr(check,'factory',lambda *a:SimpleNamespace(count=lambda *a,**kw:20))
    monkeypatch.setattr(check,'load_secret',lambda *a:'fake-test-key')
    requests=[]
    class Response:
        status=200
        def __enter__(self):return self
        def __exit__(self,*a):return False
    class Opener:
        def open(self,request,timeout):
            ledger=json.loads((parent/'SHARED_API_LEDGER.json').read_bytes())
            expected_reserve=147456+16384*(2 if first_fails and requests else 1)
            assert ledger['unknown_usage_reserved']==expected_reserve
            requests.append(json.loads(request.data))
            assert '/task/' not in request.data.decode()
            if len(requests)==1 and first_fails:
                raise TimeoutError()
            return Response()
    monkeypatch.setattr(check.urllib.request,'build_opener',lambda *a:Opener())
    response=dict(usage=dict(prompt_tokens=20,completion_tokens=10),choices=[dict(message={
        'content':'{"command":"printf probe","reason":"probe"}'})])
    monkeypatch.setattr(check,'body',lambda *a:json.dumps(copy.deepcopy(response)).encode())
    assert check.run()==0
    assert [r['model'] for r in requests][:2]==['z-ai/glm-5.3-flash','z-ai/glm-5.3']
    assert len(requests)==(2 if first_fails else 3)
    report=json.loads((out/'SUMMARY.json').read_bytes())
    assert report['flash_generic_gate_passed'] is not first_fails
    assert report['full_model_tokenizer_verified'] is False
    assert report['ledger']['requests']==86+len(requests)
    assert report['ledger']['unknown_usage_reserved']==147456+(16384 if first_fails else 0)
    assert report['ledger']['tokens']==396037+30*(len(requests)-(1 if first_fails else 0))
    assert report['clock']['elapsed_s']>=4167.23
    assert not (parent/'RETIREMENT_OWNER.lock').exists()
