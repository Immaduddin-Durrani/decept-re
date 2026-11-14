# Worker-02 evidence recovery audit — compact summary

Generated 2026-11-14 10:50 UTC (15:50 PKT). Read-only: no models, VMs, qualification or episodes were run; no ledger, assignment, result or live file was changed.

## Scope
- Owned: worker-02, allocation `team-host-local-tail-402-176-322-v3`, 176 episode IDs. All 176 are `completed` in the live ledger and present once in the live `EPISODE_INDEX.jsonl`; IDs match the published report exactly (no missing/extra/duplicate IDs). `8db41d07616257fe` is in the 176 and completed.
- Published report: `docs/team-progress/worker-02/20261114T085218Z-research-outcomes.json` @ origin/main `66ba5f5`, sha256 `a974e9b51bffea9737bd70060cab828ce099ab29e3b44ef52ccfa6548ea50511` — reports 117 solved / 59 unsolved.
- Foreign appendix (worker-03-owned, executed on Hamza, **not counted in 176**): c4992830844b2c69, 9ae44f31859447df, 64af6550da8f3e21.

## Result verification (176 owned)
| Category | Episodes | Published outcome |
|---|---|---|
| A. Original `RESULT_V2.json` recovered, raw bytes hash-match published `result_sha256` | **172** | 114 solved / 58 unsolved |
| B. Only a byte-identical result rebuilt from a preserved `RESULTS_V2.jsonl` row | 0 (all 107 rebuilt files now also have their original) | – |
| C. Summary/index evidence only (published export + live ledger/index) | **4** | 3 solved / 1 unsolved |
| D. Mismatch / missing | 0 | – |

- For all 172 category-A episodes the original result agrees with the published outcome, turns, termination, tokens and submission count (0 disagreements), and the original `API_ACCOUNTING.json` hash-matches the published `accounting_sha256` (172/172).
- All A originals come from the 14 Nov 12:23 shadow copy (also present in the 13 Nov copy where finished by then).
- Category C: `4dac6bfa6257ad8d`, `9c783bca87cf8125`, `c348f2c77fbb3a59`, `f52dee405952cf31` — all finished in the final window (07:29–08:50 UTC) **after** the 12:23 snapshot. Earlier interrupted attempts of 9c783bca and f52dee40 exist and match older published hashes; c348f2c7's in-progress final run (checkpoint, 6 requests/responses) is in the snapshot. Not found: their final result files. Not claimed lost.
- Foreign appendix: all 3 originals recovered and hash-matched to the published foreign records.
- 117/59 remains the reported count. It is supported by original source results for 172 episodes and by summary evidence only for 4.

## Restored-from-row files (107)
`data/portable-windows/worker-recovered-20261114/` holds 107 `RESULT_V2.json` files **rebuilt from recovered `RESULTS_V2.jsonl` rows** (not originals found on disk). Each equals its published hash; each now also has its original in the shadow-copy extract, which takes precedence. Provenance (source JSONL path/hash, line, method, script hash, restored/expected hash): `RESTORED_FROM_ROW_PROVENANCE.json`.

## Supporting records (verified attempts, 172 episodes)
Present for all 172: transcript (gzip/JSONL integrity OK), checkpoint, step index, API request and response files, admission records, context snapshots, tool and oracle command records, episode configuration, API accounting. API files: 2549 requests / 2505 responses vs 2603 published turns (differences come from retries, errors and resumed continuations whose earlier turns sit in prior attempts). Exact wire/stream byte verification: PARTIAL (no published hashes for these). Transcript files across all copies: 744 (9 unreadable partial winfr copies; verified-attempt transcripts all readable).

## Why the first audit (audit176.json) said results_row=false for all 176
A schema bug: it looked for a top-level `episode_id`, but rows nest it in `assignment.episode_id`. It also only looked under `runs/*/episodes/<id>` in winfr output, matched filenames without 8.3-name handling, ignored transcripts (stored under the execution ID, not the study ID) and never looked at shadow copies. Its "lost" conclusions are superseded.

## Changed conclusions vs earlier statements
- "No shadow copies" was wrong (checked without admin rights). Two exist and contained the originals.
- The 6 "unrecovered" run folders are fully present in the shadow copy.
- 172/176 original results are verified, not 107.

## Limitations
316 access-denied folders: NOT_SEARCHED. OneDrive cloud/version history, teammate PCs, team releases: NOT_SEARCHED. VM images (~307 GB) left in the shadow copies, not hashed; a stopped first copy attempt put 11 images (~29.5 GB) in the snap4 extract, 2 of them incomplete and marked do-not-use in MANIFEST.json. The broad hash scan was stopped; only targeted carved-file hashing ran. Shadow copies can be deleted by Windows. Not a complete whole-PC search.


# Paper readiness — unresolved items only

1. **4 final-window results lack source files** (4dac6bfa6257ad8d, 9c783bca87cf8125, c348f2c77fbb3a59, f52dee405952cf31; 3 solved, 1 unsolved). Outcome-level analysis can use the published records, but disclose them as summary-supported. Ask whether any other copy of `runs/20261114-115122` exists, made after 13:50 PKT.
2. **Exact prompt/response reproducibility**: request/response files are present for all 172 verified attempts but not byte-verified (no published hashes). The API-file count difference (2549 requests / 2505 responses / 2603 turns) needs a reconciliation from attempt history before any turn-level claim.
3. **Turn-level behavioural analysis**: transcripts are present and readable for the verified attempts. 14 episodes are resumed continuations, so turn chains span earlier attempts; link them before analysis.
4. **Duplicate selection and primary eligibility**: still unadjudicated per DUPLICATE_ATTEMPT_POLICY; earlier interrupted attempts (e.g. 9c783bca, f52dee40) must stay linked, not counted.
5. **Qualification/protocol stratification**: review flags are in the published export; qualification evidence and VM images were not re-verified (images left in shadow copies).
6. **Preservation risk**: shadow copies can be purged by Windows. Before relying on them, copy the needed VM images to a separate disk; E: lacks space for all ~307 GB.
7. **Not searched**: 316 access-denied folders, OneDrive cloud, teammate copies.
