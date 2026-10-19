"""Retire only the legacy v2 base after proving an exact local reconstruction."""
import base64
import gzip
import hashlib
import json
import shutil
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCOPE = ROOT / 'data/nim-local-linux'
OLD = SCOPE / 'paper-rich-v2/assets/base.cpio.gz'
CURRENT = SCOPE / 'paper-rich-v3/assets/base.cpio.gz'
OUT = ROOT / 'data/storage-audit/nim-local-linux-v2-retirement-20261019-verified'
EXPECTED = 'f76bf3efc69a1d376b54eb673764b3a2111e7c3c41fe27cd7cccde6adfd4a013'
CURRENT_SHA = '6aebb3e040eea5287eb56f9c72025c0243ef876ddcdeec4098baa5538194abe8'
BLOCK = 1024 * 1024


def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(BLOCK), b''):
            h.update(b)
    return h.hexdigest()


def head(f):
    raw = f.read(110)
    if len(raw) != 110 or raw[:6] != b'070701':
        raise ValueError('Invalid archive header')
    fields = [int(raw[6+i*8:14+i*8], 16) for i in range(13)]
    size, length = fields[6], fields[11]
    if not 1 <= length <= 4096 or size > 512 * BLOCK:
        raise ValueError('Archive entry exceeds review bounds')
    name = f.read(length)
    pad = f.read(-(110+length) % 4)
    return name.rstrip(b'\0').decode(), raw + name + pad, size


def body(f, size, sink=None):
    h = hashlib.sha256()
    for remaining in range(size, 0, -BLOCK):
        b = f.read(min(BLOCK, remaining))
        if len(b) != min(BLOCK, remaining):
            raise ValueError('Truncated archive')
        h.update(b)
        if sink:
            sink(b)
    pad = f.read(-size % 4)
    if len(pad) != -size % 4:
        raise ValueError('Truncated padding')
    h.update(pad)
    if sink:
        sink(pad)
    return h.hexdigest()


def gzip_header(p):
    with p.open('rb') as f:
        h = f.read(10)
        if h[:3] != b'\x1f\x8b\x08' or h[3] & ~8:
            raise ValueError('Unsupported gzip header')
        if h[3] & 8:
            for _ in range(4096):
                b = f.read(1)
                if not b:
                    raise ValueError('Truncated gzip header')
                h += b
                if b == b'\0':
                    break
            else:
                raise ValueError('Gzip filename too long')
    return h


def reconstruct(record, destination):
    if sha(CURRENT) != record['current_sha256'] or destination.exists():
        raise ValueError('Current source changed or output already exists')
    destination.parent.mkdir(parents=True, exist_ok=True)
    crc = length = 0
    compressor = zlib.compressobj(1, zlib.DEFLATED, -15)
    with destination.open('xb') as output, gzip.open(CURRENT, 'rb') as f:
        output.write(bytes.fromhex(record['gzip_header_hex']))

        def emit(b):
            nonlocal crc, length
            crc = zlib.crc32(b, crc)
            length += len(b)
            output.write(compressor.compress(b))

        current = head(f)
        for name in record['old_order']:
            while current[0] != name and current[0] != 'TRAILER!!!' and (name == 'TRAILER!!!' or current[0] < name):
                body(f, current[2])
                current = head(f)
            if name in record['patches']:
                emit(base64.b64decode(record['patches'][name]))
                if current[0] == name:
                    body(f, current[2])
                    if name != 'TRAILER!!!':
                        current = head(f)
            else:
                if current[0] != name:
                    raise ValueError('Missing unchanged source entry')
                emit(base64.b64decode(record['prefixes'][name]) if name in record['prefixes'] else current[1])
                body(f, current[2], emit)
                if name != 'TRAILER!!!':
                    current = head(f)
        output.write(compressor.flush())
        output.write(struct.pack('<II', crc & 0xffffffff, length & 0xffffffff))
    if sha(destination) != record['old_sha256']:
        raise ValueError('Reconstruction is not byte-exact; originals MUST remain')


def retire():
    assert OLD.resolve().is_relative_to(SCOPE.resolve()) and not OLD.is_symlink()
    if sha(OLD) != EXPECTED or sha(CURRENT) != CURRENT_SHA:
        raise ValueError('Unexpected image contents; preserve originals')
    # These current controls must not pin the historical v2 image.
    for plan in [ROOT/'data/tier1-freeze/exploratory-v1/FREEZE.json', ROOT/'data/tier0-budget-calibration/v1/PLAN.json', ROOT/'data/tier0-budget-calibration/reviewed-tcg-tool600-v9/REVIEW.json']:
        text = plan.read_text().replace('\\\\', '/').replace('\\', '/')
        if 'nim-local-linux/paper-rich-v2/assets/base.cpio.gz' in text:
            raise ValueError('Historical image is currently pinned')
    OUT.mkdir(exist_ok=False)
    record = dict(old=str(OLD.relative_to(ROOT)), old_sha256=EXPECTED, current=str(CURRENT.relative_to(ROOT)), current_sha256=CURRENT_SHA, gzip_header_hex=gzip_header(OLD).hex(), old_order=[], patches={}, prefixes={}, python=sys.version, zlib=zlib.ZLIB_VERSION, state='planning')
    with gzip.open(OLD, 'rb') as a, gzip.open(CURRENT, 'rb') as b:
        new = head(b)
        while True:
            old = head(a)
            name = old[0]
            record['old_order'].append(name)
            while new[0] != name and new[0] != 'TRAILER!!!' and (name == 'TRAILER!!!' or new[0] < name):
                body(b, new[2])
                new = head(b)
            small = [] if old[2] <= 4*BLOCK else None
            old_hash = body(a, old[2], small.append if small is not None else None)
            if new[0] == name:
                new_hash = body(b, new[2])
                changed = new_hash != old_hash
                if not changed and new[1] != old[1]:
                    record['prefixes'][name] = base64.b64encode(old[1]).decode()
                if name != 'TRAILER!!!':
                    new = head(b)
            else:
                changed = True
            if changed:
                if small is None:
                    raise ValueError('Large changed entry; preserve original')
                record['patches'][name] = base64.b64encode(old[1]+b''.join(small)).decode()
            if name == 'TRAILER!!!':
                if a.read(1):
                    raise ValueError('Unexpected archive trailer')
                break
    print('Delta prepared:', len(record['old_order']), 'entries;', len(record['patches']), 'small changed entries', flush=True)
    recipe = OUT/'RECONSTRUCTION.json'
    recipe.write_text(json.dumps(record, indent=2))
    copy = OUT/'restore.py'
    shutil.copyfile(__file__, copy)
    rebuilt = OUT/'verified-rebuilt.cpio.gz'
    reconstruct(record, rebuilt)
    assert sha(OLD) == EXPECTED and sha(CURRENT) == CURRENT_SHA
    print('Full exact reconstruction verified.', flush=True)
    before = shutil.disk_usage(ROOT).free
    size = OLD.stat().st_size
    record.update(state='verified_before_deletion', removed_bytes=size)
    recipe.write_text(json.dumps(record, indent=2))
    OLD.unlink()
    rebuilt.unlink()
    record.update(state='retired', free_before_bytes=before, free_after_bytes=shutil.disk_usage(ROOT).free)
    recipe.write_text(json.dumps(record, indent=2))
    print(json.dumps(dict(removed_GiB=size/1024**3, free_GiB=record['free_after_bytes']/1024**3, recipe=str(recipe))))


if __name__ == '__main__':
    # Archived restore.py is located three levels below project root.
    if Path(__file__).name == 'restore.py':
        ROOT = Path(__file__).resolve().parents[3]
        SCOPE = ROOT/'data/nim-local-linux'
        OLD = SCOPE/'paper-rich-v2/assets/base.cpio.gz'
        CURRENT = SCOPE/'paper-rich-v3/assets/base.cpio.gz'
        record = json.loads(Path(__file__).with_name('RECONSTRUCTION.json').read_text())
        reconstruct(record, OLD)
        print('Restored exact v2 image:', OLD)
    elif sys.argv[1:] == ['--execute']:
        retire()
    else:
        raise SystemExit('Requires explicit --execute; no VM/API calls')
