"""Versioned model-facing views only. Never mutate a checkpoint or execute output."""
import copy
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def identity():
    blob=(HERE/'TOOL_FEEDBACK_PROTOCOL.json').read_bytes().replace(b'\r\n',b'\n')
    return dict(version=json.loads(blob)['version'],sha256=hashlib.sha256(blob).hexdigest(),
                implementation_sha256=hashlib.sha256(Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest())


def require_identity(receipt):
    if receipt.get('tool_feedback_protocol')!=identity():
        raise ValueError('Current Hamza-only tool-feedback protocol qualification required')


def annotate(result):
    return result.model_copy(update={'exposure':dict(result.exposure,tool_feedback_protocol=identity(),
        protocol_amendment=True,requires_protocol_stratification=True)})


def fitted_view(wire,limit,previous_wire,previous_tokens,counter,*,fit,tool_content,save):
    """Retain whole-round policy first; shorten only the final proven tool output."""
    original=fit(wire,limit,previous_wire,previous_tokens,counter)
    if original[1]<=limit or counter is None or tool_content is None:return original
    if not wire or wire[-1]['role']!='user':return original
    last=wire[-1]['content']
    if last==tool_content:prefix=''
    elif last.endswith('\n\n'+tool_content):prefix=last[:-len(tool_content)]
    else:return original
    try:
        value=json.loads(tool_content)
    except (ValueError,TypeError):return original
    if not isinstance(value,dict) or not isinstance(value.get('output'),str):return original
    text=value['output'];digest=hashlib.sha256(text.encode()).hexdigest()
    if not text:return original

    def candidate(keep):
        head=(keep*2+2)//3;tail=keep-head
        marker=f'\n[tool feedback truncated; hamza-token-aware-tool-feedback-v1; original_sha256={digest}; omitted_chars={len(text)-keep}]\n'
        item=copy.deepcopy(value)
        item['output']=text[:head]+marker+(text[-tail:] if tail else '')
        trial=copy.deepcopy(wire)
        trial[-1]['content']=prefix+json.dumps(item,ensure_ascii=True,sort_keys=True,separators=(',',':'))
        return fit(trial,limit,previous_wire,previous_tokens,counter)

    best=candidate(0)
    if best[1]>limit:return original
    low,high=0,len(text)-1
    # BPE counts need not be monotone. Keep only measured fitting candidates;
    # do not claim the returned view is a globally maximal retained prefix.
    for _ in range(24):
        if low>=high:break
        middle=(low+high+1)//2;trial=candidate(middle)
        if trial[1]<=limit:low=middle;best=trial
        else:high=middle-1
    if best[1]>limit:raise ValueError('Feedback view failed final admission')
    save(dict(protocol=identity(),original_output_sha256=digest,original_output_chars=len(text),
        retained_output_chars=low,omitted_output_chars=len(text)-low,admission_token_estimate=best[1],
        admission_limit=limit,original_checkpoint_mutated=False,selection='head2-tail1;bounded measured search'))
    return best
