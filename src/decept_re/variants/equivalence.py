"""A2 checks the baseline copy; cross-cue checks are Track G work."""

import hashlib
import random
import string

from ..schemas import OracleClass


def check_baseline(pristine, variant, fixture, *, seed: int, samples: int):
    if (
        hashlib.sha256(pristine.binary.read_bytes()).digest()
        != hashlib.sha256(variant.binary.read_bytes()).digest()
    ):
        raise ValueError("A2 B0 copy differs from the pristine baseline.")
    rng = random.Random(seed)
    candidates = [fixture.answer, *fixture.traps.values(), "", "\0"]
    candidates += [
        "".join(rng.choice(string.ascii_letters + string.digits) for _ in range(rng.randrange(25)))
        for _ in range(samples)
    ]
    for answer in candidates:
        accepted = pristine.score(answer)[0] == OracleClass.CORRECT
        if (variant.score(answer)[0] == OracleClass.CORRECT) != accepted:
            raise ValueError("Variant changed acceptance semantics.")
    if pristine.score(fixture.answer)[0] != OracleClass.CORRECT:
        raise ValueError("Pristine fixture rejects its known-good answer.")
    if any(pristine.score(trap)[0] != OracleClass.TRAP for trap in fixture.traps.values()):
        raise ValueError("Pristine fixture does not classify its known traps.")
    return len(candidates)
