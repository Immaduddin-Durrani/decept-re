"""Build a bounded public support ZIP from reviewed, committed files (offline)."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PAPER = Path('paper/tier1-20261115')
SOURCE_ROOTS = {'src', 'scripts', 'tools', 'tests', 'configs', 'portable', 'notebooks'}
SOURCE_TOP = {'.env.example', 'README.md', 'pyproject.toml', 'Makefile',
              'kaggle_project.py', 'requirements.txt', 'requirements-dev.txt',
              'requirements-nim-candidates.txt', 'requirements-rich-linux.in'}
SOURCE_DOCS = {'AGENTS.md', 'docs/research_evidence_retention.md',
               'docs/team-progress/RESEARCH_REPORTING_RULES.md',
               'docs/tier1_emh30x1_20261101.md', 'docs/emh_and_turn26_20261101.md',
               'docs/mistral_plus6_diagnostic_20261101.md',
               'docs/mistral_stream_backup_probe_20261101.md'}


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=ROOT)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def csv_bytes(rows: list[dict]) -> bytes:
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode('utf-8')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--max-bytes', type=int, default=20_000_000)
    args = parser.parse_args()
    output = args.out.resolve()
    if output.exists():
        raise SystemExit('Refusing to overwrite an existing archive: ' + str(output))
    if args.max_bytes <= 0:
        raise SystemExit('--max-bytes must be positive')

    tracked = git('ls-files', '-z').decode('utf-8').rstrip('\0').split('\0')
    files: dict[str, bytes] = {}
    sources = []
    selected = []
    for name in sorted(tracked):
        path = Path(name)
        destination = None
        transform = False
        if name.startswith((PAPER / 'submission-support').as_posix() + '/'):
            destination = path.relative_to(PAPER / 'submission-support').as_posix()
        elif name.startswith((PAPER / 'supplement').as_posix() + '/'):
            destination = path.relative_to(PAPER).as_posix()
        elif path.parent == PAPER and (path.name.startswith('reproduce') and path.suffix == '.py'
                                     or path.name in {'verify_support.py', 'overleaf-main.tex'}):
            destination = path.name
        elif name.startswith('docs/submission-support/') and path.name.endswith('_COLLECTION_PROMPT.txt'):
            destination = 'collection-prompts/' + path.name
        elif name.startswith(('docs/submission-support/worker-02/',
                              'docs/submission-support/worker-03/')):
            destination = 'host-evidence/' + path.relative_to('docs/submission-support').as_posix()
        elif (path.parts[0] in SOURCE_ROOTS or name in SOURCE_TOP or name in SOURCE_DOCS):
            if path.suffix.lower() not in {'.pdf', '.png', '.jpg', '.jpeg'}:
                destination = 'source/' + name
                transform = path.suffix == '.ipynb'
        if destination is None:
            continue
        selected.append(name)
        original = (ROOT / path).read_bytes()
        data = original
        note = 'Committed publication source copy; historical run bindings are separate.'
        if transform:
            book = json.loads(data)
            for cell in book.get('cells', []):
                if cell.get('cell_type') == 'code':
                    cell['outputs'] = []
                    cell['execution_count'] = None
            data = (json.dumps(book, indent=1) + '\n').encode('utf-8')
            note = 'Notebook source cells preserved; output/count removed only in publication copy.'
        if destination in files:
            raise ValueError('Duplicate archive path: ' + destination)
        files[destination] = data
        if destination.startswith('source/'):
            sources.append(dict(path=destination, original_repository_path=name,
                                original_sha256=sha(original), packaged_sha256=sha(data), note=note))

    # Dirty/untracked evidence is never silently incorporated. Git handles
    # canonical line endings when comparing both staged and unstaged edits.
    commit = git('rev-parse', 'HEAD').decode().strip()
    changed = set(git('diff', '--name-only', '-z', 'HEAD').decode().rstrip('\0').split('\0'))
    conflicts = sorted(changed.intersection(selected))
    if conflicts:
        raise SystemExit('Included files differ from committed source: ' + ', '.join(conflicts))

    files['source/SOURCE_SNAPSHOT_MANIFEST.csv'] = csv_bytes(sources)
    binding = {
        'built_utc': datetime.now(timezone.utc).isoformat(),
        'repository': 'https://github.com/Immaduddin-Durrani/decept-re',
        'commit': commit,
        'git_tree': git('rev-parse', 'HEAD^{tree}').decode().strip(),
        'included_files_match_commit': True,
        'manuscript_sha256': sha(files['overleaf-main.tex']),
        'historical_execution_source_bindings': 'See evidence/*-result-lineage.csv and saved reports; publication commit is not a replacement.',
        'source_file_count': len(sources),
        'external_asset_scope': 'VM images, private inputs, model payloads and tokenizer binaries retained separately; no new runs required for offline analysis.',
    }
    files['SOURCE_COMMIT.json'] = (json.dumps(binding, indent=2) + '\n').encode()
    index = [dict(path=name, bytes=len(data), sha256=sha(data)) for name, data in sorted(files.items())]
    files['FILE_INDEX.csv'] = csv_bytes(index)
    files['SHA256SUMS.txt'] = ''.join(sha(data) + '  ' + name + '\n' for name, data in sorted(files.items())).encode()

    archive = io.BytesIO()
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo('decept-re-support/' + name, date_time=(2026, 12, 5, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    payload = archive.getvalue()
    if len(payload) >= args.max_bytes:
        raise SystemExit(f'Archive would be {len(payload)} bytes; strict limit is below {args.max_bytes}. Nothing written.')
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        bad = z.testzip()
        if bad is not None:
            raise ValueError('ZIP CRC failed: ' + bad)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as f:
        f.write(payload)
    print(json.dumps(dict(path=str(output), bytes=len(payload), sha256=sha(payload),
                          files=len(files), commit=commit, crc='passed'), indent=2))


if __name__ == '__main__':
    main()
