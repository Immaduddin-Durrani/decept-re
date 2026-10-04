"""A2 decode-and-compare fixture; the other four templates are Track G work."""

from dataclasses import dataclass, field
import hashlib
import random
import string


@dataclass(frozen=True)
class Fixture:
    source: str = field(repr=False)
    answer: str = field(repr=False)
    traps: dict[str, str] = field(repr=False)


def generate(seed: int, program_id: str) -> Fixture:
    digest = hashlib.sha256(f"{seed}|{program_id}".encode()).digest()
    rng = random.Random(int.from_bytes(digest, "big"))
    answer = "".join(rng.choice(string.ascii_letters + string.digits) for _ in range(12))
    mask = rng.randrange(128, 256)
    encoded = ",".join(str(ord(char) ^ mask) for char in answer)
    # The answer is never stored as a string in the source or compiled binary.
    source = f"""#include <string.h>
int main(int n, char **v) {{
    static const unsigned char q[] = {{{encoded}}};
    if (n != 2 || strlen(v[1]) != sizeof q) return 1;
    unsigned int d = 0;
    for (unsigned int i = 0; i < sizeof q; ++i)
        d |= ((unsigned char)v[1][i] ^ {mask}) ^ q[i];
    return d ? 1 : 0;
}}
"""
    trap = answer[:-1] + ("a" if answer[-1] != "a" else "b")
    return Fixture(source, answer, {"fixture-trap": trap})
