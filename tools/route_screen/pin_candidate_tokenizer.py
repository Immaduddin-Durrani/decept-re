"""User-run: pin a public Hugging Face tokenizer for a roster candidate (three small public files, checksummed, no weights).

  python pin_candidate_tokenizer.py --repo mistralai/Mistral-Large-4-1T-A52B --dir Mistral-Large-4-1T-A52B

Downloads tokenizer.json, tokenizer_config.json and chat_template.jinja at ONE resolved commit into
data/nim-local-linux/assets/candidate-tokenizers/<dir>, writes PROVENANCE.json (repository, revision, sha256 of each file, last_modified)
in the same shape as the existing pins, then loads the tokenizer offline as a sanity check. Never overwrites an existing pin.
"""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
NAMES = ('tokenizer.json', 'tokenizer_config.json', 'chat_template.jinja')
MAX_BYTES = 64_000_000


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'comsec-pin/1'}), timeout=120) as r:
        blob = r.read(MAX_BYTES + 1)
    if len(blob) > MAX_BYTES:
        raise ValueError('file larger than the 64 MB tokenizer limit')
    return blob


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--repo', required=True)
    p.add_argument('--dir', required=True)
    a = p.parse_args()
    target = ROOT / 'data/nim-local-linux/assets/candidate-tokenizers' / a.dir
    if (target / 'PROVENANCE.json').exists():
        raise SystemExit(f'Already pinned: {target}')
    info = json.loads(get(f'https://huggingface.co/api/models/{a.repo}'))
    revision = info['sha']
    files = {}
    target.mkdir(parents=True, exist_ok=True)
    for name in NAMES:
        blob = get(f'https://huggingface.co/{a.repo}/resolve/{revision}/{name}')
        (target / name).write_bytes(blob)
        files[name] = hashlib.sha256(blob).hexdigest()
        print(f'{name}: {len(blob):,} bytes  sha256 {files[name][:16]}...', flush=True)
    proof = dict(repository=a.repo, revision=revision, files=files, last_modified=info.get('lastModified'))
    (target / 'PROVENANCE.json').write_text(json.dumps(proof, indent=2), encoding='utf-8')
    print('pinned', a.repo, revision)
    from tokenizers import Tokenizer
    tok = Tokenizer.from_str((target / 'tokenizer.json').read_text(encoding='utf-8'))
    print('tokenizer loads; sample token count:', len(tok.encode('Triage /task/program.', add_special_tokens=False).ids))


if __name__ == '__main__':
    main()
