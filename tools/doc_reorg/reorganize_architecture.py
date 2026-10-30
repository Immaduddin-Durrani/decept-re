"""Reorganize architecture.txt into compact architecture + verbatim research record.

Nothing is deleted: every original line is placed verbatim in exactly one of
the compact architecture or the research record, and the complete original is
archived with a checksum. Run once; refuses to overwrite. No network/VM/API.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARCH = ROOT / "PROMPTS (DON'T DELETE)" / "architecture.txt"
ARCHIVE = ROOT / "docs/archive/architecture_full_20261030.txt"
RECORD = ROOT / "docs/research_record/RESEARCH_RECORD.txt"
INDEX = ROOT / "docs/architecture_reorganization_20261030.md"
ORIGINAL_SHA = "3c9815161f8f76c3cc9a415aea9e9d3f363a7b0ce37e2a7fc8022223d5d5656b"
FOOTER_SHA = "2cbab89ce7e764b05f9714c6b38ed03b1b8f9fb8adac1df1b751e13fdcd7c6be"
TOTAL = 13313

# (first line, last line, destination, label); contiguous and exhaustive.
PIECES = [
    (1, 12, "ARCH", "Title, document header, section 0 heading"),
    (13, 107, "ARCH", "0.106 durable reading/Tier1 reference; 0.107 remaining Tier1 preparation"),
    (108, 2676, "REC", "Part A: dated status log 0.105 down to 0.13 (newest first)"),
    (2677, 2749, "ARCH", "0.1-0.6 maintenance rules; 0.7 disk cleanup; 0.9 input immutability"),
    (2750, 3826, "REC", "Part B: Kaggle-era status 0.11, 0.12, 0.10, 0.8"),
    (3827, 4030, "ARCH", "Sections 1-3 (summary, scope/tiers, principles); section 4 heading and repository tree"),
    (4031, 4338, "REC", "Part C: section 4.0-4.1 implementation chronology"),
    (4339, 4406, "ARCH", "Section 5 environments and execution model"),
    (4407, 4687, "REC", "Part D: section 6 Kaggle workflow (6.1-6.16)"),
    (4688, 4961, "ARCH", "Sections 7-10; section 11.1-11.7"),
    (4962, 5074, "REC", "Part E: section 11.8-11.8b candidate rosters"),
    (5075, 5429, "ARCH", "Sections 11.9-15 (fallback, config, data model, statistics, validation)"),
    (5430, 5495, "REC", "Part F: section 16 team workflow"),
    (5496, 5620, "ARCH", "Sections 17-20 (optimization, security, dependencies, tradeoffs)"),
    (5621, 8438, "REC", "Part G1: section 21 architecture decisions D-001..D-169"),
    (8439, 13085, "REC", "Part G2: section 22 findings F-001..F-261"),
    (13086, 13308, "REC", "Part G3: section 23 ideas I-001..I-037"),
    (13309, 13313, "ARCH", "Section 24 mandatory final prompt (verbatim, last in file)"),
]


def txt(nl, *lines):
    return b"".join(l.encode("ascii") + nl for l in lines)


def current_state(nl):
    return txt(nl, *"""0.A DOCUMENT MAP (2026-10-30; D-170)
      This file is the COMPACT, CURRENT architecture. The full dated chronology
      was moved verbatim, not summarized away. Paths relative to D:/Comsec/Project:
        docs/archive/architecture_full_20261030.txt (+ .sha256): complete original,
          13,313 lines, byte-for-byte. Never edit.
        docs/research_record/RESEARCH_RECORD.txt: verbatim dated status log,
          decisions D-001..D-169, findings F-001..F-261, ideas I-001..I-037,
          moved legacy design sections (4.x, 6, 11.8, 16). Append-only; new D-/F-/I-
          entries are appended at the end of the matching Part G log there.
        docs/architecture_reorganization_20261030.md: source-to-destination index
          for every original line range, key-claim map and verification result.
      Rules 0.2-0.4 below mention Sec. 21-23: those logs now live in the record.
      Update THIS file only for current design/state changes; log the reason there.

0.B CURRENT STATE SUMMARY (verified 2026-10-30; details in 0.106/0.107 and the record)
      Project: controlled study of false non-code cues on open-weight RE agents.
      Tier0 calibration complete; Tier1 exploratory design FROZEN and UNLAUNCHED.
      Freeze: data/tier1-freeze/calibrated-v3/FREEZE.json (sha256 8088cc265fe3de7445ffd5664df0d2b1d126098655e9c6198dad8bc1a9a6d208),
        config 05619a189c1f954ce114c7190161b18da8fbcb2d200e91553cd83b7f3e960539,
        status frozen_not_authorized_to_launch; authorized seconds/requests/tokens = 0.
        Parent: exploratory-v1 freeze d4666826...7702a6d (immutable). Portable policy:
        configs/experiment/tier1_calibrated_v3_policy.json.
      Design: 3 models (nvidia/nemotron-3.5-super-vl-120b-a12b, z-ai/glm-5.3-flash,
        stepfun-ai/step-5-preview) x 15 fresh programs (5 templates x 3) x 10 conditions
        x 2 trials = 900 episodes; no automatic expansion; no 3/3.5 equivalence claim.
      Episode limits (uniform): 48 turns, 10800 s, 1.1M tokens incl unknown-usage
        reservations, context 20480, generation 8192 incl reasoning, 3 submissions,
        format corrections inside the same caps, 540 s per attempt, max 3 transient
        retries (15/30/60 s), 3 s shared spacing, Step5 streaming, one active VM,
        tool commands 600 s.
      Analysis: bounded-KL/Bonferroni, program as unit; families DP12, dLie12,
        direct18, HB3 (separate 95% coverage); algorithm TAR = NA; exploratory scope,
        original power/precision benchmarks failed and are not waived.
      Calibration: original 60 = 52 solved / 7 valid failures / 1 infra NA; 5 separate
        diagnostics = 4 solved / 1 valid 48-turn failure; 56 of 60 ever solved (not a
        uniform rate, not 59/60). Feasibility/resource planning only; pilot rows never
        enter Tier1.
      Storage: 17 obsolete VM snapshots retired 2026-10-24 (29.96 GiB); exact old VM
        resume unavailable; 31,070 retained files verified; check with
        scripts/verify_retained_research.ps1 (no launch).
      Budget: planning ceilings only (90 slices x 10: 3105 h, 174,960 attempts,
        1,034,236,800 tokens). 900 x 3 h alone is 2700 h; a ~600 h practical total
        needs a recorded prospective resource/sampling decision before launch.
      Standing constraints: user-owned monitoring (0.6); no workload/API/VM launch,
        no push, no cleanup, no delegation unless explicitly requested; never print
        .env values or private answer controls; infrastructure failures are not model
        failures; frozen settings change only by new version/decision.
      Remaining Tier1 work: see 0.107 (bounded campaign supervisor/ledger, resume,
        current TIER1_RUNTIME_PREFLIGHT.json, explicit slice authorization, resource
        decision, focused offline validation before any live work).
""".split("\n")[:-1])


def note_41(nl):
    return txt(nl, "4.x NOTE (D-170): the dated implementation chronology 4.0-4.1 moved verbatim to",
        "    docs/research_record/RESEARCH_RECORD.txt Part C. Current code lives under src/,",
        "    tools/route_screen/ and scripts/; qualified CODE_ROOT is in 0.107.", "")


def note_6(nl):
    return txt(nl, "---------------------------------------------------------------------",
        "6. KAGGLE WORKFLOW / LAUNCH PROTOCOL - CONDENSED (D-170)",
        "---------------------------------------------------------------------",
        "Full text 6.1-6.16 (Kaggle datasets, kernels, quota protocol, launcher, split-host",
        "guide) is preserved verbatim in the record, Part D. Kaggle/T4x2/TCG was the earlier",
        "platform; current execution is local Windows, QEMU/WHPX offline guests, hosted NIM",
        "inference (5.2). Standing rules that still apply:",
        "- Never start a live workload (API, VM, GPU, build) without fresh explicit user",
        "  authorization of its bounded spending; a stale answer is never reused (was 6.14).",
        "- User owns monitoring of long runs (0.6); provide a progress command instead.",
        "- Checkpoint at the smallest useful unit; results are append-only, idempotent and",
        "  episode IDs deterministic; infra errors are retried/reviewed, not scored as",
        "  model failure (6.10, 6.12, 6.13, P8, D-005).",
        "- Kaggle credentials only from project .env, never global; /kaggle/input is",
        "  read-only (0.9); do not bulk-download Kaggle model weights/backends (6.15, 6.16).",
        "- Work on main; push only when the user asks; never force-push (16.9).", "")


def note_118(nl):
    return txt(nl, "11.8 NOTE (D-170): candidate rosters 11.8, 11.8a, 11.8b moved verbatim to the record,",
        "    Part E (historical screening picks; Kimi retired, Gemma4 on hold, local-weight",
        "    allocation). CURRENT frozen Tier1 roster: Nemotron 3.5 Super, GLM 5.3 Flash,",
        "    Step5 Preview. Conditional Tier2 shortlist (not selected/authorized): Nemotron",
        "    Ultra 550B, Laguna XS 2.1, GPT-OSS 20B (I-029).", "")


def note_16(nl):
    return txt(nl, "---------------------------------------------------------------------",
        "16. TEAM WORKFLOW - CONDENSED (D-170)",
        "---------------------------------------------------------------------",
        "Full text 16.1-16.12 is in the record, Part F. Summary: critical-path contracts",
        "(schemas.py, config) first; then independent tracks G (generator), H (harness/",
        "oracle), C (compute), A (analysis/writing); schema/config/oracle/frozen changes",
        "need review (16.8); per user override work on main and push only when asked, no",
        "force-push (16.9); shard assignments recorded in docs/run_log.md.", "")


def record_additions(nl):
    return txt(nl, "",
        "=====================================================================",
        "ENTRIES ADDED AT REORGANIZATION (2026-10-30) - append further entries below",
        "=====================================================================",
        "",
        "D-170 | 2026-10-30 | User/Codex | ACTIVE",
        "  Area: documentation architecture",
        "  Decision: Split the 13,313-line architecture.txt into (1) a compact current",
        "    architecture.txt, (2) docs/research_record/RESEARCH_RECORD.txt holding the",
        "    verbatim dated status log, decisions, findings, ideas and moved legacy design",
        "    sections, and (3) a complete verbatim archive with SHA-256. The source-to-",
        "    destination index is docs/architecture_reorganization_20261030.md. New D-/F-/I-",
        "    entries append to the record; section 24 stays last in architecture.txt.",
        "  Reason: Every new session must read the whole architecture; duplicated status",
        "    narratives and superseded 'current' instructions obscured what governs now.",
        "  Alternatives: summarize and overwrite (rejected: loses unique facts); keep one",
        "    file (rejected: reading cost).",
        "  Impact: Documentation only. No frozen setting, result, allowance or code changed.",
        "    Rule 0.3 append-only logs now live in the record. Reading checklists (0.106)",
        "    must read architecture.txt, the index and, for history, the record.",
        "",
        "F-262 | 2026-10-30 | Codex | related: D-170",
        "  Finding: Reorganization verified by tools/doc_reorg/reorganize_architecture.py:",
        "    original SHA-256 3c981516...5656b recorded; every original line is in exactly one",
        "    destination, byte-identical; all D-/F-/I- IDs present; section 24 footer bytes",
        "    unchanged (sha256 2cbab89c...7c6be). Results in the index document.",
        "  Confidence: measured by script; no scientific content changed.", "")


def main():
    if ARCHIVE.exists() or RECORD.exists() or INDEX.exists():
        sys.exit("Refusing to overwrite an existing reorganization output")
    data = ARCH.read_bytes()
    if hashlib.sha256(data).hexdigest() != ORIGINAL_SHA:
        sys.exit("architecture.txt is not the expected original; refusing")
    nl = b"\r\n" if b"\r\n" in data else b"\n"
    lines = data.splitlines(keepends=True)
    assert len(lines) == TOTAL, len(lines)
    ARCHIVE.write_bytes(data)
    ARCHIVE.with_name(ARCHIVE.name + ".sha256").write_text(ORIGINAL_SHA + " *" + ARCHIVE.name + "\n")
    cover = []
    for a, b, *_ in PIECES:
        cover.extend(range(a, b + 1))
    assert cover == list(range(1, TOTAL + 1)), "ranges must tile 1..N exactly once"

    inserts = {12: current_state(nl), 4030: note_41(nl), 4406: note_6(nl), 4961: note_118(nl), 5429: note_16(nl)}
    arch, rec = [], []
    amap, rmap = {}, {}
    count = {"ARCH": 0, "REC": 0}
    rec_head = txt(nl, "RESEARCH RECORD - architecture decisions, findings, ideas, dated status log",
        "Project: Do False Clues Fool AI Reverse-Engineering Agents? (CSE 455)",
        "Created 2026-10-30 (D-170) from docs/archive/architecture_full_20261030.txt",
        "(original SHA-256 " + ORIGINAL_SHA + ").",
        "Parts below are VERBATIM original line ranges, marked by their original line numbers.",
        "Append-only: add new D-/F-/I- entries at the end. See",
        "docs/architecture_reorganization_20261030.md for the source-to-destination index.", "")
    rec.append(rec_head)
    count["REC"] = rec_head.count(b"\n")
    for a, b, dest, label in PIECES:
        body = b"".join(lines[a - 1:b])
        if dest == "ARCH":
            amap[(a, b)] = count["ARCH"] + 1
            arch.append(body); count["ARCH"] += b - a + 1
            if b in inserts:
                arch.append(inserts[b]); count["ARCH"] += inserts[b].count(b"\n")
        else:
            head = txt(nl, "", "=====================================================================",
                       "VERBATIM ORIGINAL LINES %d-%d: %s" % (a, b, label),
                       "=====================================================================", "")
            rec.append(head); count["REC"] += head.count(b"\n")
            rmap[(a, b)] = count["REC"] + 1
            rec.append(body); count["REC"] += b - a + 1
    add = record_additions(nl); rec.append(add)
    ARCH.write_bytes(b"".join(arch)); RECORD.write_bytes(b"".join(rec))

    # ---- verification (re-read from disk) ----
    new_arch = ARCH.read_bytes().splitlines(keepends=True)
    new_rec = RECORD.read_bytes().splitlines(keepends=True)
    report = []
    for a, b, dest, label in PIECES:
        src = lines[a - 1:b]
        if dest == "ARCH":
            s = amap[(a, b)]; got = new_arch[s - 1:s - 1 + (b - a + 1)]; where = ARCH.name; rng = (s, s + b - a)
        else:
            s = rmap[(a, b)]; got = new_rec[s - 1:s - 1 + (b - a + 1)]; where = RECORD.name; rng = (s, s + b - a)
        assert got == src, "mismatch in %d-%d" % (a, b)
        report.append((a, b, label, where, rng))
    footer = b"".join(lines[13309 - 1:])
    assert hashlib.sha256(footer).hexdigest() == FOOTER_SHA
    assert b"".join(new_arch).endswith(footer) and hashlib.sha256(b"".join(new_arch)[-len(footer):]).hexdigest() == FOOTER_SHA
    ids = lambda bs: set(re.findall(rb"^([DFI]-\d{3})\b", bs, re.M))
    orig_ids = ids(data); new_ids = ids(b"".join(new_arch) + b"".join(new_rec))
    assert orig_ids <= new_ids, sorted(orig_ids - new_ids)
    summary = dict(original_lines=TOTAL, architecture_lines=len(new_arch), record_lines=len(new_rec),
        ids_original=len(orig_ids), ids_now=len(new_ids), footer_sha256=FOOTER_SHA)
    (ROOT / "docs/research_record/REORG_VERIFICATION.json").write_text(json.dumps(summary, indent=2) + "\n")
    rows = "\n".join("| %d-%d | %s | %s | %d-%d |" % (a, b, l, w, r[0], r[1]) for a, b, l, w, r in report)
    INDEX.write_text(INDEX_TEMPLATE.format(rows=rows, **summary), encoding="utf-8")
    print(json.dumps(summary, indent=2))


INDEX_TEMPLATE = """# Architecture reorganization index — 30 October 2026 (D-170)

`PROMPTS (DON'T DELETE)/architecture.txt` (13,313 lines) was split without deleting content.

| Document | Role | Lines |
|---|---|---:|
| `PROMPTS (DON'T DELETE)/architecture.txt` | Compact current architecture: rules, current-state summary, stable design sections, mandatory section 24 last | {architecture_lines} |
| `docs/research_record/RESEARCH_RECORD.txt` | Verbatim dated status log, decisions, findings, ideas and moved legacy design sections; append-only | {record_lines} |
| `docs/archive/architecture_full_20261030.txt` | Complete original, byte-for-byte; SHA-256 `3c9815161f8f76c3cc9a415aea9e9d3f363a7b0ce37e2a7fc8022223d5d5656b` in the `.sha256` sidecar | 13313 |

Added text (not original): architecture.txt gained 0.A document map, 0.B current-state summary and four short
"moved/condensed" notes (4.x, 6, 11.8, 16); the record gained a header, per-part banners and D-170/F-262.
Everything else is an unchanged original line.

## Source-to-destination index

Original line numbers refer to the archive. Destination line numbers refer to the new files.

| Original lines | Content | Destination file | Destination lines |
|---|---|---|---|
{rows}

## Key-claim map (pointers; resolve by searching the ID in the record)

| Claim | Where |
|---|---|
| Frozen calibrated-v3 Tier1, 900 cells | architecture 0.106/0.107/0.B; D-165, D-166, D-167; F-256, F-257; `docs/tier1_calibrated_freeze_20261022.md` |
| 56/60 ever solved, not a uniform rate | F-256, F-260; D-165; `docs/calibration_findings_20261022.md` |
| Nemotron 3 to 3.5 substitution; no equivalence claim | D-157, D-158 (superseded in part by D-165); F-248, F-249 |
| 540 s attempts, max 3 retries; format corrections in caps | D-160, D-162, D-163; F-250, F-251, F-252 |
| Retention and snapshot retirement | D-164, D-168; F-258, F-259; `docs/snapshot_retirement_20261024.md` |
| Worst-case resource ceiling and the 600 h conflict | D-165; architecture 0.107 |
| Statistical method and exploratory scope | D-129, D-131, D-132; F-219 to F-222; architecture 14.9 to 14.11 |
| Cue designs, reviews, adjudication | D-109, D-110; F-194 to F-200; architecture 8.6, 8.10 |
| Step5 requalification waiver | D-128; F-218 |
| Execution route adoption | D-103; F-188 |
| One-VM/TCG continuations | D-139 to D-143; F-229 to F-233 |
| Kimi retirement (HTTP 410) | D-077; F-157, F-158 |

## Verification (script `tools/doc_reorg/reorganize_architecture.py`)

Every original line range tiles 1..13313 exactly once and was re-read from disk byte-identical in its destination;
section 24 footer SHA-256 `2cbab89ce7e764b05f9714c6b38ed03b1b8f9fb8adac1df1b751e13fdcd7c6be` is unchanged and
last in architecture.txt; all {ids_original} original D-/F-/I- IDs are present ({ids_now} now incl. D-170, F-262).
Machine-readable result: `docs/research_record/REORG_VERIFICATION.json`.
The earlier `docs/session_reading_ledger_20261030.json` hashes describe the archived original.
"""

if __name__ == "__main__":
    main()
