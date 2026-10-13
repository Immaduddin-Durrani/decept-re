"""Pinned public tokenizer/template estimate; provider usage stays authoritative."""

import hashlib
import io
import json
import zipfile

def download_tokenizer(proof_blob, fetch):
    """Fetch only three checksum-pinned public assets; deterministic stored ZIP."""
    proof = json.loads(proof_blob)
    if set(proof['files']) != {'tokenizer.json', 'tokenizer_config.json', 'chat_template.jinja'}:
        raise ValueError('Unexpected tokenizer assets')
    target = io.BytesIO()
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_STORED) as archive:
        for name, digest in proof['files'].items():
            content = fetch(name)
            if len(content) > 20_000_000 or hashlib.sha256(content).hexdigest() != digest:
                raise ValueError('Downloaded tokenizer member checksum/size mismatch')
            member = zipfile.ZipInfo(name)
            member.create_system = 0
            archive.writestr(member, content)
        member = zipfile.ZipInfo('PROVENANCE.json')
        member.create_system = 0
        archive.writestr(member, proof_blob)
    return target.getvalue()


class TokenCounter:
    def __init__(self, blob):
        from jinja2.sandbox import ImmutableSandboxedEnvironment
        from tokenizers import Tokenizer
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

    def count(self, wire, *, effort='none', template_kwargs=None):
        options = dict(tools=[], enable_thinking=effort != 'none', low_effort=effort == 'low',
                       add_generation_prompt=True, truncate_history_thinking=True)
        options.update(template_kwargs or {})
        rendered = self.template.render(messages=wire, **options)
        return len(self.tokenizer.encode(rendered, add_special_tokens=False).ids)
