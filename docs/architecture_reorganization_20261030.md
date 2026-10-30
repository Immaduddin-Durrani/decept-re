# Architecture reorganization index — 30 October 2026 (D-170)

`PROMPTS (DON'T DELETE)/architecture.txt` (13,313 lines) was split without deleting content.

| Document | Role | Lines |
|---|---|---:|
| `PROMPTS (DON'T DELETE)/architecture.txt` | Compact current architecture: rules, current-state summary, stable design sections, mandatory section 24 last | 1297 |
| `docs/research_record/RESEARCH_RECORD.txt` | Verbatim dated status log, decisions, findings, ideas and moved legacy design sections; append-only | 12183 |
| `docs/archive/architecture_full_20261030.txt` | Complete original, byte-for-byte; SHA-256 `3c9815161f8f76c3cc9a415aea9e9d3f363a7b0ce37e2a7fc8022223d5d5656b` in the `.sha256` sidecar | 13313 |

Added text (not original): architecture.txt gained 0.A document map, 0.B current-state summary and four short
"moved/condensed" notes (4.x, 6, 11.8, 16); the record gained a header, per-part banners and D-170/F-262.
Everything else is an unchanged original line, except later D-171 edits to architecture.txt (0.106 reading text, 0.A wording, new 0.C, 0.106 file list) and the D-171 entry appended to the record.

## Source-to-destination index

Original line numbers refer to the archive. Destination line numbers refer to the new files.

| Original lines | Content | Destination file | Destination lines |
|---|---|---|---|
| 1-12 | Title, document header, section 0 heading | architecture.txt | 1-12 |
| 13-107 | 0.106 durable reading/Tier1 reference; 0.107 remaining Tier1 preparation | architecture.txt | 81-180 |
| 108-2676 | Part A: dated status log 0.105 down to 0.13 (newest first) | RESEARCH_RECORD.txt | 14-2582 |
| 2677-2749 | 0.1-0.6 maintenance rules; 0.7 disk cleanup; 0.9 input immutability | architecture.txt | 181-253 |
| 2750-3826 | Part B: Kaggle-era status 0.11, 0.12, 0.10, 0.8 | RESEARCH_RECORD.txt | 2588-3664 |
| 3827-4030 | Sections 1-3 (summary, scope/tiers, principles); section 4 heading and repository tree | architecture.txt | 254-457 |
| 4031-4338 | Part C: section 4.0-4.1 implementation chronology | RESEARCH_RECORD.txt | 3670-3977 |
| 4339-4406 | Section 5 environments and execution model | architecture.txt | 462-529 |
| 4407-4687 | Part D: section 6 Kaggle workflow (6.1-6.16) | RESEARCH_RECORD.txt | 3983-4263 |
| 4688-4961 | Sections 7-10; section 11.1-11.7 | architecture.txt | 547-820 |
| 4962-5074 | Part E: section 11.8-11.8b candidate rosters | RESEARCH_RECORD.txt | 4269-4381 |
| 5075-5429 | Sections 11.9-15 (fallback, config, data model, statistics, validation) | architecture.txt | 827-1181 |
| 5430-5495 | Part F: section 16 team workflow | RESEARCH_RECORD.txt | 4387-4452 |
| 5496-5620 | Sections 17-20 (optimization, security, dependencies, tradeoffs) | architecture.txt | 1191-1315 |
| 5621-8438 | Part G1: section 21 architecture decisions D-001..D-169 | RESEARCH_RECORD.txt | 4458-7275 |
| 8439-13085 | Part G2: section 22 findings F-001..F-261 | RESEARCH_RECORD.txt | 7281-11927 |
| 13086-13308 | Part G3: section 23 ideas I-001..I-037 | RESEARCH_RECORD.txt | 11933-12155 |
| 13309-13313 | Section 24 mandatory final prompt (verbatim, last in file) | architecture.txt | 1316-1320 |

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
last in architecture.txt; all 459 original D-/F-/I- IDs are present (461 now incl. D-170, F-262).
Machine-readable result: `docs/research_record/REORG_VERIFICATION.json`.
The earlier `docs/session_reading_ledger_20261030.json` hashes describe the archived original.
