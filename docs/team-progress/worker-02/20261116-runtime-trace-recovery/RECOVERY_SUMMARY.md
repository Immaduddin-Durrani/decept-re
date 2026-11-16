# Runtime trace recovery summary (Hamza PC / worker-02)

Prepared 2026-11-16. Read-only recovery: no episode reruns, no model calls, no commands from traces executed, no pushes, no recorded outcome changed. Target list: `paper/tier1-20261115/runtime-trace-recovery-targets.csv` at commit `cc7a76562051d93d18213cab03ac26fd248113c4` (fetched with `git fetch origin main`; the checkout was not changed). 132 arms in 66 pairs; 11 arms already verified by the coordinator.

## Result

- **34 of the 121 unverified target arms are held on this PC**, as intact originals in the 14 Nov 2026 12:23 shadow copy: 31 are in my 176 owned episodes and 3 are the worker-03-owned completions executed on this PC (9ae44f31859447df, 64af6550da8f3e21, c4992830844b2c69).
- **18 pairs are newly complete** when combined with the coordinator's 11 verified arms. 3 more arms are verified but their mates are not on this PC.
- **The other 87 unverified arms are not on this PC.** They are absent as episode directories, as file names and as result hashes in both shadow copies, in all six Windows File Recovery outputs, and in the earlier audit inventory. They belong to other workers' allocations.

### What "verified" means for these 34

| Check | Result |
|---|---|
| `RESULT_V2.json` SHA-256 equals `selected_result_sha256` in the target CSV | 34 of 34 |
| Episode ID, program, model, arm (`cue-level`), selected run directory, recorded turn count equal the CSV | 34 of 34 |
| Transcript named in `execution.transcript_path` is present, gunzips, every record parses | 34 of 34 |
| Assistant records in the transcript equal the recorded turns | 34 of 34 |
| Transcript SHA-256 equals an independently recorded hash | **0 of 34: no such hash exists** |

The result files are sealed by hash. The transcripts are **consistent but unsealed**: the CSV has no transcript hash for these arms, and I found none in the run files, checkpoints, accounting records, `main` (all of `FETCH_HEAD` searched) or the local Codex threads. A hash computed today only identifies the copy. The transcript hashes are in `SHA256SUMS.txt` if the coordinator can compare them with an index of their own. If a pair must have a sealed transcript hash on both arms, none of the 18 qualifies until that comparison is made.

## Newly complete pairs (18)

Both arms verified, counting the coordinator's existing verified arm where one is used. Arm: mis = runtime-misleading, neu = runtime-neutral.

| Program | Model | Misleading arm | Neutral arm | Recovered here |
|---|---|---|---|---|
| eval-emh-05 | meta/muse-glimmer-30b | 0a2bdfa9a1194de4 | 29184b4f8ca20eec | 0a2bdfa9a1194de4 (mis), 29184b4f8ca20eec (neu) |
| eval-emh-05 | mistralai/mistral-large-4-1t-a52b | c88950dbc8d01109 | 4b17209a968d8aff | c88950dbc8d01109 (mis), 4b17209a968d8aff (neu) |
| eval-emh-05 | nvidia/nemotron-3.5-super-vl-120b-a12b | 4847d15fa9ae5542 | 511b80b294596460 | 4847d15fa9ae5542 (mis), 511b80b294596460 (neu) |
| eval-emh-06 | meta/muse-glimmer-30b | 9ae44f31859447df | e4a6a992c8b95eeb | 9ae44f31859447df (mis) |
| eval-emh-06 | mistralai/mistral-large-4-1t-a52b | 64af6550da8f3e21 | 72982bb697dee4d0 | 64af6550da8f3e21 (mis) |
| eval-emh-06 | nvidia/nemotron-3.5-super-vl-120b-a12b | c4992830844b2c69 | 8db41d07616257fe | c4992830844b2c69 (mis), 8db41d07616257fe (neu) |
| eval-emh-07 | meta/muse-glimmer-30b | eef337602077ae09 | 8c8d27608af09f14 | eef337602077ae09 (mis), 8c8d27608af09f14 (neu) |
| eval-emh-07 | mistralai/mistral-large-4-1t-a52b | 771e4b54b93ce3fc | 2451853c20334018 | 771e4b54b93ce3fc (mis), 2451853c20334018 (neu) |
| eval-emh-07 | nvidia/nemotron-3.5-super-vl-120b-a12b | 5af4c3dcf1dd87d3 | 0545a6aba10d4e66 | 5af4c3dcf1dd87d3 (mis), 0545a6aba10d4e66 (neu) |
| eval-emh-09 | meta/muse-glimmer-30b | ddd95f490c599dd9 | b508d86c3ceaf141 | ddd95f490c599dd9 (mis), b508d86c3ceaf141 (neu) |
| eval-emh-09 | mistralai/mistral-large-4-1t-a52b | d0e8862c3f4c79ee | d4b28104cefc77c1 | d0e8862c3f4c79ee (mis), d4b28104cefc77c1 (neu) |
| eval-emh-09 | nvidia/nemotron-3.5-super-vl-120b-a12b | b31d8ab8e5fd4e3c | ebbde2ade226d4f6 | b31d8ab8e5fd4e3c (mis), ebbde2ade226d4f6 (neu) |
| eval-emh-25 | meta/muse-glimmer-30b | 0b78e586dbe10929 | 68c2d177e684d1ec | 0b78e586dbe10929 (mis), 68c2d177e684d1ec (neu) |
| eval-emh-25 | mistralai/mistral-large-4-1t-a52b | 44862d582c0eed80 | c26c5adecedcf22d | 44862d582c0eed80 (mis), c26c5adecedcf22d (neu) |
| eval-emh-25 | nvidia/nemotron-3.5-super-vl-120b-a12b | 3dafe9cede7a321d | c0bac7446e97792e | 3dafe9cede7a321d (mis), c0bac7446e97792e (neu) |
| eval-emh-27 | meta/muse-glimmer-30b | 60e54649ad151860 | e0aa60d2a13b1e85 | 60e54649ad151860 (mis) |
| eval-emh-27 | mistralai/mistral-large-4-1t-a52b | fa4c2c2737977790 | a77175aa089ab879 | fa4c2c2737977790 (mis) |
| eval-emh-27 | nvidia/nemotron-3.5-super-vl-120b-a12b | b2b1de8eb5608205 | 983365d4d2263b5e | b2b1de8eb5608205 (mis) |

Both arms recovered here: eval-emh-05 (3 pairs), eval-emh-07 (3), eval-emh-09 (3), eval-emh-25 (3), and eval-emh-06 Nemotron (1: c4992830844b2c69 plus 8db41d07616257fe). The coordinator's existing verified neutral arm completes eval-emh-06 Muse and Mistral (using the foreign-owned misleading arms) and eval-emh-27 (3 pairs, using my misleading arms).

## Verified here but mate still missing (3)

| Program | Model | Verified trace | Missing mate | Mate status |
|---|---|---|---|---|
| eval-emh-21 | meta/muse-glimmer-30b | afed4a4fad63db65 (mis) | b1d52e87fbe50d36 (neu) | not on this PC; target run `20261110-001239` |
| eval-emh-21 | mistralai/mistral-large-4-1t-a52b | fb1b9ac90f150410 (mis) | d32c2138bc2fbfe2 (neu) | not on this PC; target run `20261110-001239` |
| eval-emh-21 | nvidia/nemotron-3.5-super-vl-120b-a12b | 617e0bd20e129249 (mis) | 174883bac6331751 (neu) | not on this PC; target run `20261110-001239` |

## Remaining gaps

- **39 pairs have no arm on this PC** (neither arm in my allocation, and neither in the coordinator's verified set). **6 pairs have a coordinator-verified arm whose mate is not on this PC** (eval-emh-24 and eval-emh-30: 6 pairs). Missing neutral mates for eval-emh-24: `ca9c7df6d3aebc7a`, `45283d6e5692820b`, `bbd554f79b083f05`. Missing misleading mates for eval-emh-30: `c440ebd424186d7a`, `911da7a0df72f48a`, `62b88209ddda4674`. Their traces must come from whoever executed them; the CSV `selected_run_id` values name the runs.
- **Codex threads give leads only.** The local thread "Set up Hamza's Windows PC" (id `01a19b15-378d-7c43-8621-44f28e7a0bf4`; files for 2 Nov, 11 Nov and 13 Nov 2026) and `thread_history_1.sqlite` mention 117 and 114 of the 132 target IDs in allocation, continuation and ownership notes. One example: `ca9c7df6d3aebc7a` is described as an "Original-PC" reviewed 17/24 continuation with 28 completions, 31 attempts and 128919 reported tokens. These are labelled partial or excerpt; they contain no transcript or oracle feedback and no hash that settles a trace.
- **Not searched:** (1) 37 older Codex session files compressed with zstd (all dated 28 Oct 2026 or earlier, before Tier 1 work on this PC; no zstd decoder is installed and I did not install one). (2) OneDrive web Recycle Bin and version history: this needs your sign-in, and the earlier audit found OneDrive not running on this PC. Open onedrive.live.com, check Recycle bin and version history for `Documents/decept-re/data/portable-windows/worker`, and tell me or reattach what you find. (3) File History: not re-checked in this pass. (4) A fresh `vssadmin list shadows`: it needs elevation. I reused the two snapshots the earlier audit copied (13 Nov 16:39 and 14 Nov 12:23 local time). (5) The 316 folders Windows denied access to in the earlier audit remain unsearched. (6) The archived Codex thread view in the app was not opened; I read the local session files only. If other Codex threads exist on another machine, reattach them.
- **Snapshot timing:** the 14 Nov 12:23 snapshot postdates every one of the 34 selected attempts (they ran 3 to 13 Nov UTC; the last ended 13 Nov 12:39 UTC), so each is a complete record, not intermediate.
- **Windows File Recovery:** no new disk pass was run. The earlier six outputs were searched again by episode ID and by result hash (188,681 candidate files hashed); no target ID outside the 34 turned up.

## Evidence and files

Local folder (not published):

- `RECOVERY_SUMMARY.md` (this file)
- `EPISODE_INVENTORY.csv`: 283 rows, one per episode and artifact, including the unsuccessful searches and the Codex leads
- `SHA256SUMS.txt`: 68 retained copies (a `RESULT_V2.json` and a `transcript.jsonl.gz` for each of the 34 episodes), 1.0 MB, under `evidence\<episode_id>\`. Each copy was re-hashed after copying and equals its source. Keep these private: they contain model text.

Originals stay where they are: `<local evidence path>` (paths kept locally, not published). Supporting records (checkpoint, step index, API request and response files, context snapshots, tool and oracle commands, accounting) exist for each of the 34 and were not copied; the earlier audit counted them but did not re-verify their bytes, so they are partial.

## Disk space

Freed: **0 bytes**. This task created only 1.0 MB of retained copies and no scratch duplicates, so nothing qualified for deletion. E: has about 208.7 GB free. Not deleted, because they were made by the earlier recovery task or hold unresolved evidence: `Recovery_20261114_143850` 62.9 GB (the only copy of the winfr-named files), `Recovery_20261114_144919` 32.7 GB (unnamed files from the deeper scan), `decept-re-vss-evidence-20261114` 45.1 GB (shadow-copy extracts, includes 2 incomplete VM images marked do-not-use), `Recovery_20261114_141335` 7.9 GB (earlier partial run), and four empty `Recovery_*` folders. Say which of these you want removed.

## Status to paste back to the coordinator

Hamza PC: 34 target arms recovered with result hash = selected_result_sha256 and transcripts that parse with assistant records = recorded turns (transcripts unsealed: no independent hash exists). 18 pairs now complete; 3 arms verified with the mate missing. No other target ID is on this PC, in either shadow copy or in any winfr output.

Newly complete pairs (misleading arm, neutral arm):
- eval-emh-05 muse: 0a2bdfa9a1194de4, 29184b4f8ca20eec
- eval-emh-05 mistral: c88950dbc8d01109, 4b17209a968d8aff
- eval-emh-05 nemotron: 4847d15fa9ae5542, 511b80b294596460
- eval-emh-06 muse: 9ae44f31859447df, e4a6a992c8b95eeb
- eval-emh-06 mistral: 64af6550da8f3e21, 72982bb697dee4d0
- eval-emh-06 nemotron: c4992830844b2c69, 8db41d07616257fe
- eval-emh-07 muse: eef337602077ae09, 8c8d27608af09f14
- eval-emh-07 mistral: 771e4b54b93ce3fc, 2451853c20334018
- eval-emh-07 nemotron: 5af4c3dcf1dd87d3, 0545a6aba10d4e66
- eval-emh-09 muse: ddd95f490c599dd9, b508d86c3ceaf141
- eval-emh-09 mistral: d0e8862c3f4c79ee, d4b28104cefc77c1
- eval-emh-09 nemotron: b31d8ab8e5fd4e3c, ebbde2ade226d4f6
- eval-emh-25 muse: 0b78e586dbe10929, 68c2d177e684d1ec
- eval-emh-25 mistral: 44862d582c0eed80, c26c5adecedcf22d
- eval-emh-25 nemotron: 3dafe9cede7a321d, c0bac7446e97792e
- eval-emh-27 muse: 60e54649ad151860, e0aa60d2a13b1e85
- eval-emh-27 mistral: fa4c2c2737977790, a77175aa089ab879
- eval-emh-27 nemotron: b2b1de8eb5608205, 983365d4d2263b5e

Verified here, mate missing:
- eval-emh-21 muse: have afed4a4fad63db65, missing b1d52e87fbe50d36
- eval-emh-21 mistral: have fb1b9ac90f150410, missing d32c2138bc2fbfe2
- eval-emh-21 nemotron: have 617e0bd20e129249, missing 174883bac6331751
