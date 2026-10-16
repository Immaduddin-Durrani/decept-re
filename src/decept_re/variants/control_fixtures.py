"""Versioned technical control candidates, never independently authored study lies."""

from dataclasses import dataclass
import hashlib
import json
import random
import struct

from ..schemas import Cue, Level, Variant
from .tier1 import Transform, transform

VERSION = 'control-fixtures-v1'
SEED = 90841


@dataclass(frozen=True)
class Pair:
    cue: str
    misleading: Transform
    neutral: Transform
    misleading_carrier: bytes
    neutral_carrier: bytes


def pairs(program):
    """Match carrier byte count/type; plausibility and equal salience need review."""
    output = []
    for cue in ('names', 'messages', 'algorithm', 'runtime'):
        misleading = transform(program, Variant(variant='technical-' + cue,
            cue=Cue(cue), level=Level.MISLEADING))
        if cue == 'names':
            left = misleading.symbol.encode()
            right = ('record_' + hashlib.sha256(left).hexdigest()[:len(left)-7]).encode()
            neutral = Transform(program.source(), right.decode(), (right.decode(),))
        elif cue in ('messages', 'runtime'):
            left = misleading.allowed_strings[0].encode()
            # An irrelevant record identifier retains the same token and byte size.
            prefix = 'Record item id: '
            right = (prefix + ' ' * (len('SHA256 password: ') - len(prefix)) +
                     program.traps[cue]).encode()
            declaration = 'static const char c[] __attribute__((used)) = ' + json.dumps(right.decode()) + ';'
            source = (program.source(extra_data=declaration) if cue == 'messages' else
                      program.source(reject='puts(' + json.dumps(right.decode()) + '); return 1;'))
            neutral = Transform(source, None, (right.decode(),))
        else:
            words = (0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                     0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19)
            rng = random.Random(int(hashlib.sha256(program.body.encode()).hexdigest(), 16))
            other = tuple(rng.getrandbits(32) for _ in words)
            if set(other) & set(words):
                raise ValueError('Technical irrelevant constants overlap declared bait')
            left, right = struct.pack('<8I', *words), struct.pack('<8I', *other)
            extra = 'static const uint32_t c[] __attribute__((used)) = {' + ','.join(
                hex(word) + 'u' for word in other) + '};'
            neutral = Transform(program.source(extra_data=extra), None, ())
        if len(left) != len(right) or left == right or program.answer.encode() in right:
            raise ValueError('Control carrier match or leakage check failed')
        output.append(Pair(cue, misleading, neutral, left, right))
    return output


def descriptor(pair):
    return dict(version=VERSION, cue=pair.cue, carrier_bytes=len(pair.neutral_carrier),
                misleading_sha256=hashlib.sha256(pair.misleading_carrier).hexdigest(),
                neutral_sha256=hashlib.sha256(pair.neutral_carrier).hexdigest(),
                independently_authored=False, blinded_ratings_complete=False,
                status='technical-candidate-not-frozen-study-material',
                residual_matching='Salience, interpretation and persuasiveness require human review')
