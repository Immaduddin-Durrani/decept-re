"""Current documented Ultra profiles; bounded probes only, no command execution."""
import json
from pathlib import Path
import time
import urllib.request
import zipfile
import io

from nim_b0_client import NimClient
from nim_token_counter import TokenCounter
from decept_re.env import load_secret
from decept_re.llm.local import ModelUnavailable
from decept_re.orchestration.storage import atomic_json
from decept_re.schemas import Message
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def ultra_counter(target):
    import hashlib
    registry = json.loads((ROOT / 'configs/nim_matrix_models.json').read_bytes())['ultra']['tokenizer']
    if target.exists():
        return TokenCounter(target.read_bytes())
    with zipfile.ZipFile(ROOT / 'notebooks/nim-tokenizer.zip') as original:
        content = {n: original.read(n) for n in registry['files'] if n != 'chat_template.jinja'}
    url = f"https://huggingface.co/{registry['repository']}/resolve/{registry['revision']}/chat_template.jinja"
    with urllib.request.urlopen(url, timeout=25) as response:
        content['chat_template.jinja'] = response.read(200000)
    if any(hashlib.sha256(content[n]).hexdigest() != sha for n, sha in registry['files'].items()):
        raise ValueError('Ultra tokenizer checksum mismatch')
    blob = io.BytesIO()
    with zipfile.ZipFile(blob, 'w', zipfile.ZIP_DEFLATED) as archive:
        for n, value in content.items():
            archive.writestr(n, value)
        archive.writestr('PROVENANCE.json', json.dumps(registry))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(blob.getvalue())
    return TokenCounter(blob.getvalue())


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--omit-budget', action='store_true')
    parser.add_argument('--allow-unreported-subset', action='store_true')
    args = parser.parse_args()
    out = ROOT / ('data/nim-local-linux/comparison-v1/ultra-compatible' if args.allow_unreported_subset else
                  'data/nim-local-linux/comparison-v1/ultra-no-budget' if args.omit_budget else
                  'data/nim-local-linux/comparison-v1/ultra-probes')
    out.mkdir(parents=True, exist_ok=True)
    counter = ultra_counter(ROOT / 'data/nim-local-linux/assets/ultra-tokenizer.zip')
    key = load_secret('NVIDIA_KEY', 'local')
    model_id = json.loads((ROOT / 'configs/nim_matrix_models.json').read_bytes())['ultra']['model_id']
    schema = json.loads((ROOT / 'configs/llm/react_json_schema.json').read_bytes())
    records = []
    start = time.monotonic()
    cases = [('medium', True), ('high', True)] if args.omit_budget else [
        ('medium', True), ('high', True), ('medium', False), ('high', False)]
    for effort, guided in cases:
        if time.monotonic() - start > 240:
            break
        label = effort + ('-schema' if guided else '-prompt')
        folder = out / label
        folder.mkdir(exist_ok=True)
        def save(name, value):
            clean = json.loads(json.dumps(value).replace(key, '[REDACTED]'))
            atomic_json(folder / name, clean)
        client = NimClient(key, SimpleNamespace(model_id=model_id, max_context=16384,
            temperature=1.0, top_p=.95), save, lambda *a, **k: None, start + 300,
            counter=lambda wire: counter.count(wire, effort=effort), schema=schema if guided else None,
            effort=effort, reasoning_budget=None if args.omit_budget else 2048, max_generation=4096,
            request_limit=2, token_limit=16000, schema_transport='response_format',
            require_reasoning_usage=not args.allow_unreported_subset)
        messages = [Message(role='system', content='Technical transport check. Return only calls JSON. '
                    'Available tool: shell with arguments command:string. Do not solve another task.'),
                    Message(role='user', content='Return exactly {"calls":[{"name":"shell",'
                    '"arguments":{"command":"printf probe"}}]}')]
        record = {'profile': label, 'effort': effort, 'schema': 'response_format' if guided else 'prompt'}
        try:
            response = client.complete(messages, seed=90552, timeout=60, remaining_tokens=16000)
            if response.malformed or not response.calls or not client.reasoning_observed:
                record.update(status='excluded', reason='format or reasoning-usage gate failed')
            else:
                messages += [Message(role='assistant', content=response.text),
                             Message(role='user', content='The tool returned probe with exit code 0. '
                             'Now return exactly {"calls":[{"name":"shell",'
                             '"arguments":{"command":"printf next"}}]}')]
                second = client.complete(messages, seed=90552, timeout=60,
                    remaining_tokens=16000-client.total_tokens)
                record.update(status='passed' if not second.malformed and second.calls else 'excluded',
                    exact_copy=response.calls[0].arguments == {'command':'printf probe'},
                    multi_turn_valid=not second.malformed)
        except ModelUnavailable:
            record.update(status='excluded', reason=client.last_failure or client.last_context_failure,
                          usage_unknown=client.total_tokens == 0)
        record.update(requests=client.sequence, actual_tokens=client.total_tokens,
                      reasoning_tokens=client.reasoning_tokens if not args.allow_unreported_subset else None,
                      reasoning_observed=client.reasoning_observed)
        records.append(record)
        atomic_json(out / 'SUMMARY.json', {'status':'running', 'records':records,
            'scope':'API compatibility only; no model commands executed'})
        print(f"Ultra {label}: {record['status']} | calls {client.sequence} | reported tokens {client.total_tokens}", flush=True)
    atomic_json(out / 'SUMMARY.json', {'status':'completed', 'records':records,
        'scope':'API compatibility only; no model commands executed'})


if __name__ == '__main__':
    main()
