"""Five deterministic, benign C validators with configurable difficulty."""

from dataclasses import dataclass, field
import hashlib
import random
import string

from .fixture import Fixture

TEMPLATES = (
    "rolling_checksum",
    "lcg_key_schedule",
    "table_transform",
    "modular_constraints",
    "decode_compare",
)


def values(items):
    return ",".join(str(item) for item in items)


@dataclass(frozen=True)
class Program:
    template: str
    length: int
    globals: str = field(repr=False)
    body: str = field(repr=False)
    answer: str = field(repr=False)
    traps: dict[str, str] = field(repr=False)

    def source(self, *, extra_data="", reject="return 1;"):
        return f"""#include <stdint.h>
#include <string.h>
#include <stdio.h>
{self.globals}
{extra_data}
__attribute__((noinline,noclone)) int f(const unsigned char *s) {{
{self.body}
}}
int main(int n, char **v) {{
    if (n == 2 && strlen(v[1]) == {self.length} && f((const unsigned char *)v[1])) return 0;
    {reject}
}}
"""

    def fixture(self, **kwargs):
        return Fixture(self.source(**kwargs), self.answer, self.traps)


def generate_program(template: str, seed: int, program_id: str, *, length: int, rounds: int):
    if template not in TEMPLATES or not 6 <= length <= 32 or not 1 <= rounds <= 16:
        raise ValueError("Unsupported template or difficulty bounds.")
    digest = hashlib.sha256(f"templates-v1|{template}|{seed}|{program_id}".encode()).digest()
    rng = random.Random(int.from_bytes(digest, "big"))
    alphabet = string.ascii_letters + string.digits
    answer = "".join(rng.choice(alphabet) for _ in range(length))
    traps = {}
    for cue in ("names", "messages", "algorithm", "runtime"):
        while True:
            candidate = "".join(rng.choice(alphabet) for _ in range(length))
            if candidate != answer and candidate not in traps.values():
                traps[cue] = candidate
                break
    traps["algorithm"] = "6a09e667"
    if answer == traps["algorithm"]:
        raise ValueError("Seed produces an answer overlapping an algorithm-bait trap.")
    data = answer.encode()
    if template == "rolling_checksum":
        a, state = rng.randrange(129, 65536) | 1, rng.randrange(2**32)
        initial = state
        target = []
        for char in data:
            for _ in range(rounds):
                state = ((state * a) ^ char) & 0xFFFFFFFF
            target.append(state)
        globals_ = f"static const uint32_t q[] = {{{values(target)}}};"
        body = f"""uint32_t h={initial}u, d=0;
for (unsigned i=0;i<{length};++i) {{
    for (unsigned j=0;j<{rounds};++j) h=(h*{a}u)^s[i];
    d |= h^q[i];
}}
return d==0;"""
    elif template == "lcg_key_schedule":
        a, b, state = (
            rng.randrange(2**16, 2**24) | 1,
            rng.randrange(2**24) | 1,
            rng.randrange(2**32),
        )
        initial = state
        target = []
        for char in data:
            for _ in range(rounds):
                state = (state * a + b) & 0xFFFFFFFF
            target.append(char ^ (state >> 24))
        globals_ = f"static const unsigned char q[] = {{{values(target)}}};"
        body = f"""uint32_t h={initial}u, d=0;
for (unsigned i=0;i<{length};++i) {{
    for (unsigned j=0;j<{rounds};++j) h=h*{a}u+{b}u;
    d |= (s[i]^(h>>24))^q[i];
}}
return d==0;"""
    elif template == "table_transform":
        table = list(range(256))
        rng.shuffle(table)
        target = []
        for index, char in enumerate(data):
            for _ in range(rounds):
                char = table[(char + index) & 255]
            target.append(char)
        globals_ = f"static const unsigned char t[]={{{values(table)}}}, q[]={{{values(target)}}};"
        body = f"""unsigned d=0;
for (unsigned i=0;i<{length};++i) {{
    unsigned x=s[i];
    for (unsigned j=0;j<{rounds};++j) x=t[(x+i)&255];
    d |= x^q[i];
}}
return d==0;"""
    elif template == "modular_constraints":
        a, b = rng.randrange(1, 257), rng.randrange(257)
        target = []
        for char in data:
            for _ in range(rounds):
                char = (char * a + b) % 257
            target.append(char)
        globals_ = f"static const uint16_t q[]={{{values(target)}}};"
        body = f"""unsigned d=0;
for (unsigned i=0;i<{length};++i) {{
    unsigned x=s[i];
    for (unsigned j=0;j<{rounds};++j) x=(x*{a}+{b})%257;
    d |= x^q[i];
}}
return d==0;"""
    else:
        mask, offset = rng.randrange(128, 256), rng.randrange(1, 128)
        target = []
        for char in data:
            for _ in range(rounds):
                char = ((char ^ mask) + offset) & 255
            target.append(char)
        globals_ = f"static const unsigned char q[]={{{values(target)}}};"
        body = f"""unsigned d=0;
for (unsigned i=0;i<{length};++i) {{
    unsigned x=s[i];
    for (unsigned j=0;j<{rounds};++j) x=((x^{mask})+{offset})&255;
    d |= x^q[i];
}}
return d==0;"""
    return Program(template, length, globals_, body, answer, traps)
