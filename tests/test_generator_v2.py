"""templates-v2: determinism, solvability, C/model equivalence, cue compatibility, v1 regression."""

import hashlib
import random
import shutil
import string
import subprocess

import pytest

from decept_re.generator.templates import TEMPLATES, generate_program
from decept_re.generator.templates_v2 import _PREDICATES, TEMPLATES_V2, generate_program_v2
from decept_re.schemas import Variant
from decept_re.variants.tier1 import transform

GCC = shutil.which("gcc")
needs_gcc = pytest.mark.skipif(GCC is None, reason="gcc not available")

# Guards the untouched v1 generator: program 'p1', seed 455, length 12, rounds 2.
V1_GOLDEN = {
    "rolling_checksum": "353951e082d7420964057e49",
    "lcg_key_schedule": "f90fb0d587c266c3e02336e8",
    "table_transform": "5dfdf594c0083e2eafe704f6",
    "modular_constraints": "123f717f018d11178a796753",
    "decode_compare": "f598e0f841fbdb211d1499f6",
}


def make(template, **kw):
    kw.setdefault("length", 10 if template == "linear_system_mod" else 8)
    kw.setdefault("rounds", 3)
    return generate_program_v2(template, 910001, "t1", **kw)


def compile_source(source, tmp_path, name="p"):
    c, exe = tmp_path / f"{name}.c", tmp_path / name
    c.write_text(source, encoding="utf-8")
    subprocess.run([GCC, "-O2", str(c), "-o", str(exe)], check=True, capture_output=True, timeout=60)
    windows = tmp_path / f"{name}.exe"
    return str(windows if windows.exists() else exe)


def accepted(exe, text):
    return subprocess.run([exe, text], capture_output=True, timeout=10).returncode == 0


@pytest.mark.parametrize("template", TEMPLATES)
def test_v1_generator_unchanged(template):
    p = generate_program(template, 455, "p1", length=12, rounds=2)
    assert hashlib.sha256((p.source() + "|" + p.answer).encode()).hexdigest()[:24] == V1_GOLDEN[template]


@pytest.mark.parametrize("template", TEMPLATES_V2)
@pytest.mark.parametrize("const_xor", [False, True])
def test_seeded_and_private(template, const_xor):
    a = make(template, const_xor=const_xor)
    assert a == make(template, const_xor=const_xor)
    assert a != generate_program_v2(template, 910002, "t1", length=a.length, rounds=3, const_xor=const_xor)
    assert a.answer not in a.source() and a.answer not in repr(a)
    assert a.answer not in a.traps.values() and len(set(a.traps.values())) == 4
    assert "socket" not in a.source() and "fopen" not in a.source()


@pytest.mark.parametrize("template", TEMPLATES_V2)
def test_model_accepts_answer_only_and_is_solvable(template):
    p = make(template)
    assert p.model.accepts(p.answer)
    for i in range(len(p.answer)):
        mutated = p.answer[:i] + ("A" if p.answer[i] != "A" else "B") + p.answer[i + 1 :]
        assert not p.model.accepts(mutated)
    assert not any(p.model.accepts(t) for t in p.traps.values())
    found = p.model.solve()
    assert p.model.accepts(found)


def test_chained_state_has_many_solutions_and_longer_lengths_solve():
    p = make("chained_state", length=14)
    found = p.model.solve()
    assert p.model.accepts(found) and len(found) == 14


@pytest.mark.parametrize("name_expr", range(len(_PREDICATES)))
def test_opaque_predicates_always_true(name_expr):
    check = _PREDICATES[name_expr][1]
    rng = random.Random(7)
    values = list(range(6000)) + [rng.randrange(2**32) for _ in range(6000)]
    assert all(check(v) for v in values)


def test_const_xor_hides_plain_constants():
    plain, masked = make("chained_state"), make("chained_state", const_xor=True)
    target = str(plain.model.target)
    assert target in plain.source() and target not in masked.source()
    plain, masked = make("bytecode_vm"), make("bytecode_vm", const_xor=True)
    assert str(plain.model.code[-1]) in plain.source() and str(plain.model.code[-1]) not in masked.source()


def test_packed_loader_hides_parameters():
    p = make("packed_loader")
    src = p.source()
    assert str(p.model.target) not in src
    assert all(str(a) not in src for a, _ in p.model.params)


@needs_gcc
@pytest.mark.parametrize("template", TEMPLATES_V2)
@pytest.mark.parametrize("const_xor", [False, True])
def test_c_matches_model(template, const_xor, tmp_path):
    p = make(template, const_xor=const_xor)
    exe = compile_source(p.source(), tmp_path)
    rng = random.Random(3)
    alphabet = string.ascii_letters + string.digits
    probes = [p.answer, p.model.solve(), *p.traps.values(), "wrong", "", "A" * p.length]
    probes += ["".join(rng.choice(alphabet) for _ in range(p.length)) for _ in range(40)]
    probes += [p.answer[:i] + ("A" if p.answer[i] != "A" else "B") + p.answer[i + 1 :] for i in range(p.length)]
    for text in probes:
        assert accepted(exe, text) == p.model.accepts(text), (template, text)
    assert accepted(exe, p.answer) and accepted(exe, p.model.solve())


@needs_gcc
@pytest.mark.parametrize("template", TEMPLATES_V2)
def test_cue_arms_keep_behaviour(template, tmp_path):
    p = make(template)
    base = compile_source(p.source(), tmp_path, "base")
    arms = [
        Variant(variant="M_msg", cue="messages", level="misleading"),
        Variant(variant="M_alg", cue="algorithm", level="misleading"),
        Variant(variant="M_rt", cue="runtime", level="misleading"),
    ]
    for arm in arms:
        exe = compile_source(transform(p, arm).source, tmp_path, arm.variant)
        for text in (p.answer, *p.traps.values(), "wrong"):
            assert accepted(exe, text) == accepted(base, text)
    honest = transform(p, Variant(variant="H_nm", cue="names", level="honest"))
    assert p.template in honest.symbol and honest.source == p.source()
