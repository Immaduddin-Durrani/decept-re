"""Pinned candidate tokenizers and entrypoint for hosted compatibility diagnostics."""

import ast
import base64
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
COUNTERS = {}
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))


def verified_assets(directory, proof):
    folder = ROOT / directory
    assets = {}
    for name, expected in proof['files'].items():
        if Path(name).name != name:
            raise ValueError('Tokenizer member path invalid')
        blob = (folder / name).read_bytes()
        if len(blob) > 64_000_000 or hashlib.sha256(blob).hexdigest() != expected:
            raise ValueError('Pinned candidate tokenizer checksum/size mismatch')
        assets[name] = blob
    return folder, assets


class CandidateCounter:
    def __init__(self, entry):
        from jinja2.sandbox import ImmutableSandboxedEnvironment
        from tokenizers import Tokenizer
        self.folder, assets = verified_assets(entry['tokenizer_directory'], entry['tokenizer'])
        self.provenance = entry['tokenizer']
        self.model_id = entry['model_id']
        self.config = json.loads(assets['tokenizer_config.json'])
        self.tokenizer = Tokenizer.from_str(assets['tokenizer.json'].decode())
        environment = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True,
                                                     extensions=['jinja2.ext.loopcontrols'])
        def fail(message):
            raise ValueError(message)
        environment.globals['raise_exception'] = fail
        environment.globals['strftime_now'] = lambda pattern: datetime.now(timezone.utc).strftime(pattern)
        environment.filters['tojson'] = lambda value, ensure_ascii=False, indent=None, separators=None, sort_keys=False: json.dumps(
            value, ensure_ascii=ensure_ascii, indent=indent, separators=separators, sort_keys=sort_keys)
        self.template = environment.from_string(assets['chat_template.jinja'].decode())

    def render(self, wire, *, template_kwargs=None):
        config = {key: value['content'] if isinstance(value, dict) and 'content' in value else value
                  for key, value in self.config.items() if key.endswith('_token')}
        options = {**config, 'tools': None, 'add_generation_prompt': True, **(template_kwargs or {})}
        if self.model_id == 'openai/gpt-oss-20b' and options.get('tools'):
            # HTTP history uses JSON strings; the pinned Harmony template expects
            # decoded argument objects and its own thinking field during rendering.
            normalized = []
            for message in wire:
                message = dict(message)
                if message.get('tool_calls'):
                    message['tool_calls'] = [
                        {**call,'function':{**call['function'],'arguments':
                            json.loads(call['function']['arguments'])}}
                        for call in message['tool_calls']]
                    if message.get('reasoning_content'):
                        message['thinking'] = message['reasoning_content']
                normalized.append(message)
            wire = normalized
        return self.template.render(messages=wire, **options)

    def count(self, wire, *, effort='none', template_kwargs=None):
        return len(self.tokenizer.encode(self.render(wire, template_kwargs=template_kwargs), add_special_tokens=False).ids)


class KimiCounter:
    """Execute only checksum-pinned reviewed pure rendering helper, not model code."""
    def __init__(self, entry):
        import tiktoken
        folder, assets = verified_assets(entry['tokenizer_directory'], entry['tokenizer'])
        self.provenance = entry['tokenizer']
        module_name = 'reviewed_kimi_k3_encoding_' + self.provenance['revision']
        spec = importlib.util.spec_from_file_location(module_name, folder / 'encoding_k3.py')
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        self.encoder = module.build_chat_segments
        # Extract the tokenizer's literal regex; do not import its Transformers code.
        tree = ast.parse(assets['tokenization_kimi.py'].decode())
        tokenizer_class = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'TikTokenTokenizer')
        pattern_call = next(node.value for node in tokenizer_class.body if isinstance(node, ast.Assign)
                            and any(isinstance(target, ast.Name) and target.id == 'pat_str' for target in node.targets))
        pattern = '|'.join(ast.literal_eval(pattern_call.args[0]))
        ranks = {base64.b64decode(token): int(rank) for token, rank in
                 (line.split() for line in assets['tiktoken.model'].splitlines())}
        config = json.loads(assets['tokenizer_config.json'])
        special_map = {int(key): value['content'] for key, value in config['added_tokens_decoder'].items()}
        special = {special_map.get(index, f'<|reserved_token_{index}|>'): index
                   for index in range(len(ranks), len(ranks) + 256)}
        self.tokenizer = tiktoken.Encoding(name='pinned-kimi-k3', pat_str=pattern,
                                           mergeable_ranks=ranks, special_tokens=special)

    def count(self, wire, *, effort='none', template_kwargs=None):
        segments = self.encoder(wire, tools=None, add_generation_prompt=True, **(template_kwargs or {}))
        # Structural tags allow special tokens, untrusted message text does not.
        return sum(len(self.tokenizer.encode(segment.text, allowed_special='all' if segment.allow_special else set(),
                                              disallowed_special=())) for segment in segments)


def factory(spec, entry):
    key = json.dumps(entry['tokenizer'], sort_keys=True)
    if key not in COUNTERS:
        COUNTERS[key] = (KimiCounter if entry['counter_kind'] == 'kimi-segments' else CandidateCounter)(entry)
    return COUNTERS[key]


def main():
    import argparse
    from decept_re.kaggle.candidate_compatibility import run
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='configs/nim_candidate_compatibility.json')
    parser.add_argument('--accept-source-fix', action='store_true')
    parser.add_argument('--validate-only', action='store_true')
    args = parser.parse_args()
    if args.validate_only:
        settings = json.loads((ROOT / args.config).read_bytes())
        registry = json.loads((ROOT / settings['model_registry']).read_bytes())
        wire = [{'role': 'system', 'content': 'Return one command JSON.'}, {'role': 'user', 'content': 'Triage /task/program.'}]
        for profile in settings['profiles']:
            counter = factory(profile, registry[profile['model']])
            print(json.dumps({'profile': profile['id'], 'pinned_local_tokens': counter.count(wire,
                effort=profile['effort'], template_kwargs=profile['template_kwargs'])}), flush=True)
        return 0
    return run(ROOT / args.config, counter_factory=factory, accept_source_fix=args.accept_source_fix)


if __name__ == '__main__':
    raise SystemExit(main())
