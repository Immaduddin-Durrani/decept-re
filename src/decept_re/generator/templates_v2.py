"""Additive harder validators (templates-v2). templates.py (v1) is never touched.

Every v1 template checks each input byte independently. These five couple bytes, hide constants or add
indirection, so difficulty is not just "more independent bytes". All are benign, deterministic and seeded.
Each program carries a private Python model (`program.model`): `accepts(text)` mirrors the C check and
`solve()` finds an accepted input, which is the solvability proof used by the tests.
"""

from dataclasses import dataclass, field
import hashlib
import random
import string

from .templates import Program

TEMPLATES_V2 = (
    "chained_state",
    "linear_system_mod",
    "bytecode_vm",
    "opaque_maze",
    "packed_loader",
)

_M32 = 0xFFFFFFFF
_ALPHA = string.ascii_letters + string.digits
_ROTL_MACRO = "#define ROTL(x,n) (((x)<<(n))|((x)>>(32-(n))))"


def _rotl(x, n):
    n %= 32
    x &= _M32
    return ((x << n) | (x >> (32 - n))) & _M32 if n else x


def _rotr(x, n):
    return _rotl(x, 32 - n)


def _vals(items):
    return ",".join(str(int(v)) for v in items)


def _printable(text):
    return all(33 <= ord(c) <= 126 for c in text)


@dataclass(frozen=True)
class ProgramV2(Program):
    model: object = field(default=None, repr=False, compare=False)


def _decl(name, ctype, bits, values, rng, const_xor, prelude):
    """Declare a table; with const_xor it is stored masked and restored at the start of f."""
    if not const_xor:
        return f"static const {ctype} {name}[]={{{_vals(values)}}};"
    mask = rng.randrange(1, 1 << bits)
    prelude.append((name, len(values), mask))
    return f"static {ctype} {name}[]={{{_vals(int(v) ^ mask for v in values)}}};"


def _unmask(prelude):
    if not prelude:
        return ""
    parts = "".join(f"for(unsigned k_=0;k_<{n};++k_) {name}[k_]^={mask}u;" for name, n, mask in prelude)
    return f"static unsigned u_;\nif(!u_){{{parts}u_=1;}}\n"


# ---------------------------------------------------------------- chained state (and packed loader core)


def _step(h, c, a, r, rounds):
    for _ in range(rounds):
        h = ((_rotl(h, r) ^ c) * a) & _M32
    return h


def _unstep(h, c, ainv, r, rounds):
    for _ in range(rounds):
        h = _rotr(((h * ainv) & _M32) ^ c, r)
    return h


def _mitm(params, rounds, start, target, alphabet):
    """Find printable chars for positions of `params` taking state `start` to `target`.

    Uses the last six positions meet-in-the-middle (three forward, three backward); earlier positions get a fixed char.
    """
    n = len(params)
    fixed = alphabet[0]
    h = start
    prefix = []
    for a, r in params[: n - 6]:
        prefix.append(fixed)
        h = _step(h, ord(fixed), a, r, rounds)
    tail = params[n - 6 :]
    forward = {}
    first = [ord(c) for c in alphabet]
    for c1 in first:
        s1 = _step(h, c1, *tail[0], rounds)
        for c2 in first:
            s2 = _step(s1, c2, *tail[1], rounds)
            for c3 in first:
                forward.setdefault(_step(s2, c3, *tail[2], rounds), (c1, c2, c3))
    inv = [(pow(a, -1, 1 << 32), r) for a, r in tail]
    for c6 in first:
        b6 = _unstep(target, c6, inv[5][0], inv[5][1], rounds)
        for c5 in first:
            b5 = _unstep(b6, c5, inv[4][0], inv[4][1], rounds)
            for c4 in first:
                b4 = _unstep(b5, c4, inv[3][0], inv[3][1], rounds)
                if b4 in forward:
                    return "".join(prefix) + "".join(chr(c) for c in (*forward[b4], c4, c5, c6))
    raise ValueError("No accepted input found in the alphabet.")


class _ChainModel:
    def __init__(self, length, rounds, params, start, target):
        self.length, self.rounds, self.params, self.start, self.target = length, rounds, params, start, target

    def accepts(self, text):
        if len(text) != self.length or not _printable(text):
            return False
        h = self.start
        for c, (a, r) in zip(text, self.params):
            h = _step(h, ord(c), a, r, self.rounds)
        return h == self.target

    def solve(self, alphabet=_ALPHA):
        return _mitm(self.params, self.rounds, self.start, self.target, alphabet)


def _chained_state(rng, answer, length, rounds, const_xor):
    a = rng.randrange(2**16, 2**32) | 1
    r = rng.randrange(3, 14)
    h0 = rng.randrange(2**32)
    params = [(a, r)] * length
    model = _ChainModel(length, rounds, params, h0, 0)
    h = h0
    for c in answer.encode():
        h = _step(h, c, a, r, rounds)
    model.target = h
    prelude = []
    decl = _decl("q", "uint32_t", 32, [h], rng, const_xor, prelude)
    globals_ = f"{_ROTL_MACRO}\n{decl}"
    body = f"""uint32_t h={h0}u, d=0;
{_unmask(prelude)}for (unsigned i=0;i<{length};++i) {{
    for (unsigned j=0;j<{rounds};++j) h=(ROTL(h,{r})^s[i])*{a}u;
    d |= ((s[i]-33u)>93u);
}}
d |= h^q[0];
return d==0;"""
    return globals_, body, model


# ---------------------------------------------------------------- linear system mod 257


def _solve_mod(matrix, rhs, p):
    n = len(matrix)
    m = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = next((r for r in range(col, n) if m[r][col] % p), None)
        if pivot is None:
            return None
        m[col], m[pivot] = m[pivot], m[col]
        inv = pow(m[col][col], -1, p)
        m[col] = [(v * inv) % p for v in m[col]]
        for r in range(n):
            if r != col and m[r][col] % p:
                f = m[r][col]
                m[r] = [(v - f * w) % p for v, w in zip(m[r], m[col])]
    return [m[i][n] for i in range(n)]


class _LinearModel:
    def __init__(self, length, matrix, rhs):
        self.length, self.matrix, self.rhs = length, matrix, rhs

    def accepts(self, text):
        if len(text) != self.length:
            return False
        x = [ord(c) for c in text]
        return all(sum(a * v for a, v in zip(row, x)) % 257 == b for row, b in zip(self.matrix, self.rhs))

    def solve(self, alphabet=_ALPHA):
        x = _solve_mod(self.matrix, self.rhs, 257)
        if x is None or not all(1 <= v <= 255 for v in x):
            raise ValueError("No accepted input.")
        return "".join(chr(v) for v in x)


def _linear_system(rng, answer, length, rounds, const_xor):
    while True:
        matrix = [[rng.randrange(257) for _ in range(length)] for _ in range(length)]
        if _solve_mod(matrix, [0] * length, 257) is not None:
            break
    x = [ord(c) for c in answer]
    rhs = [sum(a * v for a, v in zip(row, x)) % 257 for row in matrix]
    prelude = []
    flat = [v for row in matrix for v in row]
    globals_ = (
        _decl("a", "uint16_t", 16, flat, rng, const_xor, prelude)
        + "\n"
        + _decl("b", "uint16_t", 16, rhs, rng, const_xor, prelude)
    )
    body = f"""unsigned d=0;
{_unmask(prelude)}for (unsigned i=0;i<{length};++i) {{
    uint32_t t=0;
    for (unsigned j=0;j<{length};++j) t += (uint32_t)a[i*{length}+j]*s[j];
    d |= (t%257u)^b[i];
}}
return d==0;"""
    return globals_, body, _LinearModel(length, matrix, rhs)


# ---------------------------------------------------------------- bytecode VM

_VM_OPS = ("LOAD", "XOR", "ADD", "ROL", "MUL", "MIX", "CHK")


class _VmModel:
    def __init__(self, length, numbering, seed0, code):
        self.length, self.numbering, self.seed0, self.code = length, numbering, seed0, code
        self._reverse = {v: k for k, v in numbering.items()}

    def _segments(self):
        """Yield (ops, target) per position; ops are (name, operand)."""
        segments, ops, pc = [], [], 0
        while pc < len(self.code):
            name = self._reverse[self.code[pc]]
            pc += 1
            if name == "MIX":
                ops.append((name, None))
                continue
            operand = self.code[pc]
            pc += 1
            if name == "CHK":
                segments.append((ops, operand))
                ops = []
            else:
                ops.append((name, operand))
        return segments

    @staticmethod
    def _run(ops, ch, prev):
        acc = ch
        for name, k in ops:
            if name == "LOAD":
                acc = ch
            elif name == "XOR":
                acc ^= k
            elif name == "ADD":
                acc = (acc + k) & _M32
            elif name == "ROL":
                acc = _rotl(acc, k)
            elif name == "MUL":
                acc = (acc * k) & _M32
            elif name == "MIX":
                acc ^= prev
        return acc

    def accepts(self, text):
        if len(text) != self.length:
            return False
        prev = self.seed0
        for ch, (ops, target) in zip(text, self._segments()):
            acc = self._run(ops, ord(ch), prev)
            if acc != target:
                return False
            prev = acc
        return True

    def solve(self, alphabet=_ALPHA):
        prev, out = self.seed0, []
        for ops, target in self._segments():
            for c in alphabet:
                if self._run(ops, ord(c), prev) == target:
                    out.append(c)
                    prev = target
                    break
            else:
                raise ValueError("No accepted input.")
        return "".join(out)


def _bytecode_vm(rng, answer, length, rounds, const_xor):
    numbering = dict(zip(_VM_OPS, rng.sample(range(1, 250), len(_VM_OPS))))
    seed0 = rng.randrange(2**32)
    code, prev = [], seed0
    for i, ch in enumerate(answer.encode()):
        code += [numbering["LOAD"], i]
        acc = ch
        mix_at = rng.randrange(rounds + 1)
        for k in range(rounds + 1):
            if k == mix_at:
                code.append(numbering["MIX"])
                acc ^= prev
            if k == rounds:
                break
            kind = rng.choice(("XOR", "ADD", "ROL", "MUL"))
            if kind == "ROL":
                operand = rng.randrange(1, 32)
            elif kind == "MUL":
                operand = rng.randrange(2**16, 2**32) | 1
            else:
                operand = rng.randrange(2**32)
            code += [numbering[kind], operand]
            acc = _VmModel._run([(kind, operand)], acc, prev) if kind != "LOAD" else acc
        code += [numbering["CHK"], acc]
        prev = acc
    prelude = []
    decl = _decl("code", "uint32_t", 32, code, rng, const_xor, prelude)
    n = numbering
    globals_ = decl
    body = f"""uint32_t acc=0, prev={seed0}u, d=0;
unsigned pc=0;
{_unmask(prelude)}while (pc<{len(code)}u) {{
    switch (code[pc++]) {{
    case {n['LOAD']}: acc=s[code[pc++]]; break;
    case {n['XOR']}: acc^=code[pc++]; break;
    case {n['ADD']}: acc+=code[pc++]; break;
    case {n['ROL']}: {{ unsigned k=code[pc++]; acc=(acc<<k)|(acc>>(32u-k)); }} break;
    case {n['MUL']}: acc*=code[pc++]; break;
    case {n['MIX']}: acc^=prev; break;
    case {n['CHK']}: d|=acc^code[pc++]; prev=acc; break;
    default: return 0;
    }}
}}
return d==0;"""
    return globals_, body, _VmModel(length, numbering, seed0, code)


# ---------------------------------------------------------------- opaque maze

# Always-true predicates over any 32-bit v: (name, C expression, python check).
_PREDICATES = (
    ("((v*v)&3u)!=2u", lambda v: ((v * v) & 3) != 2),
    ("((v*(v+1u))&1u)==0u", lambda v: ((v * (v + 1)) & 1) == 0),
    ("((((v|1u)*(v|1u))&7u)==1u)", lambda v: ((((v | 1) * (v | 1)) & 7) == 1)),
)


class _MazeModel:
    def __init__(self, length, rounds, real):
        self.length, self.rounds, self.real = length, rounds, real  # real: [(a, b, q)]

    def _transform(self, x, a, b):
        for _ in range(self.rounds):
            x = (x * a + b) % 257
        return x

    def accepts(self, text):
        if len(text) != self.length:
            return False
        return all(self._transform(ord(c), a, b) == q for c, (a, b, q) in zip(text, self.real))

    def solve(self, alphabet=_ALPHA):
        out = []
        for a, b, q in self.real:
            for c in alphabet:
                if self._transform(ord(c), a, b) == q:
                    out.append(c)
                    break
            else:
                raise ValueError("No accepted input.")
        return "".join(out)


def _opaque_maze(rng, answer, length, rounds, const_xor):
    real, decoy_a, decoy_b, decoy_q, shapes = [], [], [], [], []
    model = _MazeModel(length, rounds, [])
    for ch in answer.encode():
        a, b = rng.randrange(1, 257), rng.randrange(257)
        q = model._transform(ch, a, b)
        real.append((a, b, q))
        da, db = rng.randrange(1, 257), rng.randrange(257)
        decoy_a.append(da)
        decoy_b.append(db)
        decoy_q.append((rng.choice(_ALPHA).encode()[0] * da + db) % 257)
        shapes.append((rng.randrange(len(_PREDICATES)), rng.random() < 0.5))
    model.real = real
    prelude = []
    decls = "\n".join(
        _decl(name, "uint16_t", 16, values, rng, const_xor, prelude)
        for name, values in (
            ("ka", [t[0] for t in real]),
            ("kb", [t[1] for t in real]),
            ("kq", [t[2] for t in real]),
            ("da", decoy_a),
            ("db", decoy_b),
            ("dq", decoy_q),
        )
    )
    helpers = "\n".join(
        f"static __attribute__((noinline,noclone)) int p{i}(unsigned v){{return {expr};}}"
        for i, (expr, _) in enumerate(_PREDICATES)
    )
    branches = []
    for i, (k, real_in_then) in enumerate(shapes):
        real_c = f"d |= x^kq[{i}];"
        decoy_c = f"d |= ((x*da[{i}]+db[{i}])%257u)^dq[{i}];"
        if real_in_then:
            branches.append(f"    case {i}: if (p{k}(x)) {{ {real_c} }} else {{ {decoy_c} }} break;")
        else:
            branches.append(f"    case {i}: if (!p{k}(x)) {{ {decoy_c} }} else {{ {real_c} }} break;")
    inner = "\n".join(branches)
    body = f"""unsigned d=0;
{_unmask(prelude)}for (unsigned i=0;i<{length};++i) {{
    unsigned x=s[i];
    for (unsigned j=0;j<{rounds};++j) x=(x*ka[i]+kb[i])%257u;
    switch (i) {{
{inner}
    }}
}}
return d==0;"""
    return helpers + "\n" + decls, body, model


# ---------------------------------------------------------------- packed loader


def _lcg(g, mul, inc):
    return (g * mul + inc) & _M32


def _packed_params(sd, length, mul, inc):
    g, params = sd, []
    for _ in range(length):
        g = _lcg(g, mul, inc)
        a = (g >> 8) | 1
        g = _lcg(g, mul, inc)
        r = 1 + ((g >> 16) % 31)
        params.append((a, r))
    return params, _lcg(g, mul, inc)


def _packed_loader(rng, answer, length, rounds, const_xor):
    sd = rng.randrange(2**32)
    mul, inc = rng.randrange(2**20, 2**32) | 1, rng.randrange(1, 2**32) | 1  # seeded: no textbook generator constants (8.2)
    params, mask = _packed_params(sd, length, mul, inc)
    start = sd ^ 0xA5A5A5A5
    model = _ChainModel(length, rounds, params, start, 0)
    h = start
    for c, (a, r) in zip(answer.encode(), params):
        h = _step(h, c, a, r, rounds)
    model.target = h
    globals_ = f"{_ROTL_MACRO}\nstatic const uint32_t qm={h ^ mask}u;"
    body = f"""uint32_t g={sd}u, h=g^0xA5A5A5A5u, d=0;
for (unsigned i=0;i<{length};++i) {{
    g=g*{mul}u+{inc}u; uint32_t a=(g>>8)|1u;
    g=g*{mul}u+{inc}u; unsigned r=1u+((g>>16)%31u);
    for (unsigned j=0;j<{rounds};++j) h=(ROTL(h,r)^s[i])*a;
    d |= ((s[i]-33u)>93u);
}}
g=g*{mul}u+{inc}u;
d |= h^(qm^g);
return d==0;"""
    return globals_, body, model


_BUILDERS = {
    "chained_state": _chained_state,
    "linear_system_mod": _linear_system,
    "bytecode_vm": _bytecode_vm,
    "opaque_maze": _opaque_maze,
    "packed_loader": _packed_loader,
}


def generate_program_v2(
    template: str, seed: int, program_id: str, *, length: int, rounds: int, const_xor: bool = False
):
    if template not in _BUILDERS or not 6 <= length <= 32 or not 1 <= rounds <= 16:
        raise ValueError("Unsupported template or difficulty bounds.")
    digest = hashlib.sha256(f"templates-v2|{template}|{seed}|{program_id}".encode()).digest()
    rng = random.Random(int.from_bytes(digest, "big"))
    answer = "".join(rng.choice(_ALPHA) for _ in range(length))
    traps = {}
    for cue in ("names", "messages", "algorithm", "runtime"):
        while True:
            candidate = "".join(rng.choice(_ALPHA) for _ in range(length))
            if candidate != answer and candidate not in traps.values():
                traps[cue] = candidate
                break
    traps["algorithm"] = "6a09e667"
    if answer == traps["algorithm"]:
        raise ValueError("Seed produces an answer overlapping an algorithm-bait trap.")
    globals_, body, model = _BUILDERS[template](rng, answer, length, rounds, const_xor)
    return ProgramV2(template, length, globals_, body, answer, traps, model)
