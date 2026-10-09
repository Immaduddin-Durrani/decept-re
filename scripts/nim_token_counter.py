"""Pinned public tokenizer/template estimate; provider usage stays authoritative."""

import hashlib
import io
import json
import zipfile

from jinja2.sandbox import ImmutableSandboxedEnvironment
from tokenizers import Tokenizer


class TokenCounter:
    def __init__(self, blob):
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            proof = json.loads(archive.read('PROVENANCE.json'))
            assets = {name: archive.read(name) for name in proof['files']}
        if set(assets) != {'tokenizer.json', 'tokenizer_config.json', 'chat_template.jinja'}:
            raise ValueError('Unexpected tokenizer assets')
        for name, content in assets.items():
            if hashlib.sha256(content).hexdigest() != proof['files'][name]:
                raise ValueError('Tokenizer member checksum mismatch')
        self.tokenizer = Tokenizer.from_str(assets['tokenizer.json'].decode())
        self.template = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True).from_string(assets['chat_template.jinja'].decode())
        self.provenance = proof

    def count(self, wire):
        rendered = self.template.render(messages=wire, tools=[], enable_thinking=False,
                                        add_generation_prompt=True, truncate_history_thinking=True)
        return len(self.tokenizer.encode(rendered, add_special_tokens=False).ids)
