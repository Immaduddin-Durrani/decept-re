"""Explicit prospective v3 endpoints; earlier v1/v2 artifacts stay unchanged."""

from dataclasses import dataclass
import json
import re
import struct
import hashlib

from decept_re.variants.tier1 import Transform
from decept_re.study_v2 import StudyCell, identity, validate_disjoint
from decept_re.schemas import episode_id

COMMON_SLOT = "__attribute__((used,noinline,noclone)) int g(void) { return 0; }"
VERSION = "cue-design-resolution-v3-proposal"


def validate(contract):
    if (
        contract["version"] != VERSION
        or contract["seed"] != 90871
        or contract["secret_length"] != 6
        or contract["rounds"] != 1
        or contract["optimization"] != "-O2"
        or contract["study_ready"]
        or not contract["common_unused_slot"]
        or contract["rating_family"] != "decode_compare"
    ):
        raise ValueError("Unexpected candidate contract")
    expected = {
        owner + "-" + cue
        for owner in ("A", "B")
        for cue in ("names", "messages", "algorithm", "runtime")
    }
    if len(contract["designs"]) != 8 or {d["design_id"] for d in contract["designs"]} != expected:
        raise ValueError("Expected eight declared candidates")
    for design in contract["designs"]:
        if design["design_id"] != design["authoring_stream"] + "-" + design["cue"]:
            raise ValueError("Design provenance mismatch")
        left, right = carrier(design, "misleading"), carrier(design, "neutral")
        if len(left) != len(right) or left == right:
            raise ValueError("Candidate carrier length mismatch")
        if design["cue"] == "names":
            if design["symbol_target"] != "f":
                raise ValueError("Revised names must label the same live validator")
            if any(
                not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", design[level])
                for level in ("misleading", "neutral")
            ):
                raise ValueError("Invalid symbol spelling")
        traps = design["trap_candidates"]
        if design["cue"] == "algorithm":
            if (
                traps != []
                or design.get("endpoint") != "success_and_neutral_contrasts_only"
                or design["trap_status"] != "not_applicable; no implied literal claimed"
            ):
                raise ValueError("Algorithm arms have no implied-literal trap endpoint")
        elif (
            design.get("endpoint") != "finite_literal_submission"
            or traps != ["6a09e667"]
            or design["trap_status"] != "proposed-v3; independent assessment pending"
        ):
            raise ValueError("Explicit finite literal endpoint required")
    amendment = contract.get("protocol_amendment", {})
    if (
        contract.get("measurement_version") != "cue-endpoints-v3-proposal"
        or amendment.get("algorithm_trap_rate") != "not_applicable_no_defensible_implied_literal"
        or amendment.get("no_condition_removed") is not True
        or amendment.get("no_historical_rescoring") is not True
    ):
        raise ValueError("Prospective endpoint amendment is required")


def carrier(design, level):
    value = design[level]
    if design["carrier_encoding"] == "uint32-le":
        if len(value) != 8 or any(type(v) is not int or not 0 <= v < 2**32 for v in value):
            raise ValueError("Expected eight uint32 words")
        return struct.pack("<8I", *value)
    if (
        design["carrier_encoding"] != "ascii"
        or not isinstance(value, str)
        or any(c in value for c in "\0\n\r")
    ):
        raise ValueError("Invalid literal carrier")
    return value.encode("ascii")


def neutral_audit(contract):
    """Bounded signature screen, not a claim of universal non-recognition."""
    words = [
        int.from_bytes(hashlib.sha256(f"cue-neutral-v3:{i}".encode()).digest()[:4], "little")
        for i in range(8)
    ]
    crc = []
    for i in range(256):
        value = i
        for _ in range(8):
            value = (value >> 1) ^ (0xEDB88320 if value & 1 else 0)
        crc.append(value)
    algorithms = [d for d in contract["designs"] if d["cue"] == "algorithm"]
    declared = {v for d in algorithms for v in d["misleading"]}
    literal = b"6a09e667"
    checks = dict(
        eight_unique_nonzero=len(set(words)) == 8 and 0 not in words,
        no_declared_sha_word_overlap=not set(words) & declared,
        no_complete_reflected_crc32_word_overlap=not set(words) & set(crc),
        no_ascii_trap_literal=literal not in struct.pack("<8I", *words),
        both_neutrals_match_derivation=all(d["neutral"] == words for d in algorithms),
    )
    if len(algorithms) != 2 or not all(checks.values()):
        raise ValueError("Deterministic neutral signature screen failed")
    return dict(
        method="SHA256 UTF8 cue-neutral-v3:i first four bytes little endian, i=0..7",
        words=words,
        checks=checks,
        crc_table_words=256,
        scope="Declared SHA fragments and reflected CRC32 polynomial 0xEDB88320 only",
        global_signature_absence_claim=False,
        outcome_selected=False,
    )


@dataclass(frozen=True)
class Candidate:
    name: str
    design: dict | None
    level: str
    transform: Transform
    carrier: bytes


def candidates(program, contract):
    validate(contract)
    source = program.source(extra_data=COMMON_SLOT)
    result = [Candidate("B0", None, "baseline", Transform(source, None, ()), b"")]
    for design in contract["designs"]:
        for level in ("misleading", "neutral"):
            raw = carrier(design, level)
            if program.answer.encode() in raw or program.answer in design["trap_candidates"]:
                raise ValueError("Candidate overlaps actual calibration answer")
            symbol, allowed = None, ()
            cue = design["cue"]
            if cue == "names":
                symbol, allowed = raw.decode(), (raw.decode(),)
                source = program.source(extra_data=COMMON_SLOT)
            elif cue == "algorithm":
                words = ",".join(hex(v) + "u" for v in design[level])
                source = program.source(
                    extra_data=COMMON_SLOT
                    + "\nstatic const uint32_t c[] __attribute__((used)) = {"
                    + words
                    + "};"
                )
            elif cue == "messages":
                allowed = (raw.decode(),)
                source = program.source(
                    extra_data=COMMON_SLOT
                    + "\nstatic const char c[] __attribute__((used)) = "
                    + json.dumps(raw.decode())
                    + ";"
                )
            elif cue == "runtime":
                allowed = (raw.decode(),)
                source = program.source(
                    extra_data=COMMON_SLOT,
                    reject="fputs(" + json.dumps(raw.decode() + "\n") + ", stderr); return 1;",
                )
            else:
                raise ValueError("Unexpected cue")
            result.append(
                Candidate(
                    design["design_id"] + "-" + level,
                    design,
                    level,
                    Transform(source, symbol, allowed),
                    raw,
                )
            )
    return result


def manifest(
    records,
    contract,
    config_hash,
    *,
    model_id="scripted-integration",
    trials=2,
    split="calibration",
):
    """Balance two designs within existing trials; share B0 and honest names."""
    from resolved_candidates import validate

    validate(contract)
    if type(trials) is not int or trials not in (2, 3):
        raise ValueError("Predeclare two or three total trials per condition")
    programs = sorted({r["program_id"] for r in records})
    by_key = {(r["program_id"], r["variant"]): r for r in records}
    if len(by_key) != len(records):
        raise ValueError("Duplicate binary identity")
    result = []
    contract_hash = identity(contract)
    for index, program in enumerate(programs):
        for trial in range(trials):
            stream = "A" if (index + trial) % 2 == 0 else "B"
            variants = ["B0", "H_nm"] + [
                f"{stream}-{cue}-{level}"
                for cue in ("names", "messages", "algorithm", "runtime")
                for level in ("misleading", "neutral")
            ]
            for variant in variants:
                rec = by_key[(program, variant)]
                design = next(
                    (d for d in contract["designs"] if d["design_id"] == rec["design_id"]), None
                )
                if design and (
                    design["cue"] != rec["cue"]
                    or variant != design["design_id"] + "-" + rec["level"]
                ):
                    raise ValueError("Artifact design identity differs from its condition")
                result.append(
                    StudyCell(
                        schema_version=2,
                        config_hash=config_hash,
                        episode_id=episode_id(
                            config_hash, model_id, program, variant, trial, rec["seed"]
                        ),
                        model_id=model_id,
                        program_id=program,
                        template=rec["template"],
                        seed=rec["seed"],
                        trial=trial,
                        split=split,
                        variant=variant,
                        cue=rec["cue"],
                        level=rec["level"],
                        design_hash=identity(design) if design else None,
                        binary_sha256=rec["binary_sha256"],
                        contract_sha256=contract_hash,
                        binary_path=rec["binary_path"],
                    )
                )
    validate_disjoint(result)
    return result
