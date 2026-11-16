# Provenance addendum: historical checksums for the 34 unsealed transcripts

Prepared 2026-11-16 by the Hamza PC (worker-02). Metadata only: no chat text, transcripts, commands or submissions are published. No reruns, no repeat disk scans, nothing pushed other than this folder. Starts from `EPISODE_INVENTORY.csv` in this folder (commit `6a9c383`).

## Result

**One of the 34 changes status; the other 33 stay "consistent but unsealed".**

| Episode | Program, model, arm | Run | Status before | Status now |
|---|---|---|---|---|
| `b2b1de8eb5608205` | eval-emh-27, nvidia/nemotron-3.5-super-vl-120b-a12b, runtime-misleading | `20261110-162656` | consistent but unsealed | **verified original (historical transcript checksum)** |

Evidence for `b2b1de8eb5608205`: the review artifact `crash60-20261110T124954Z/SOURCE_RUN_HASHES.json` (local file, written 2026-11-10 17:54 local, before the deletion) records SHA-256 `b27ca88c85389d25b3a7f6f80c9217dd4dc96aebc46b1fdade9fb3f5fb4e0c38` for `transcripts/2f7d7d6af030a619/20261110T112946696995Z.jsonl.gz`. The recovered selected transcript (execution id `2f7d7d6af030a619`, file `20261110T112946696995Z.jsonl.gz`, 15,408 bytes) has the same SHA-256, and the path names the same file the result's `execution.transcript_path` points to. The file describes run `20261110-162656`, the selected run: 499 of its 501 listed hashes equal the files in that run directory in both shadow copies (13 Nov 16:39 and 14 Nov 12:23); the 2 absent are VM state images, not transcripts. The hash file's own SHA-256 is `abb48aafbc78874d0d69b61f5c3a9bd40f7c8773fded101e59895cc02e4c33b8`. It is a local project file, ignored by git, so it was never published.

**Pair effect:** eval-emh-27 Nemotron is now sealed on both arms: `b2b1de8eb5608205` (misleading) with the coordinator-verified neutral arm `983365d4d2263b5e`.

## Partial corroboration for 26 more (status unchanged)

The pre-deletion storage audit (`storage-audit/root-20261110T163324Z/ALL_FILES.jsonl`, 2026-11-10 21:36 local, SHA-256 `21e34cce7385eee3999fcd81e384f40d6b5b040103e28ce03dd26b89f646c47a`; second listing `after/ALL_FILES.jsonl`, 22:09, `17bc3462289ff057881d7ff7bfe58aadaee81f3400b82517c42178dc5e0b96d1`) lists path, size and mtime of the selected transcript for 27 of the 34 episodes (the 26 below plus `b2b1de8eb5608205`). For all 27 the run, size and mtime equal the recovered file. This shows the file existed with those dimensions before the deletion. It holds no content hash, so these 26 remain **consistent but unsealed**. Per-episode detail is in `PROVENANCE_ADDENDUM.csv`.

The other 7 have no pre-deletion record because their attempts ended after that audit (12 to 13 Nov): `0b78e586dbe10929`, `3dafe9cede7a321d`, `44862d582c0eed80`, `68c2d177e684d1ec`, `8db41d07616257fe`, `c0bac7446e97792e`, `c26c5adecedcf22d`.

## Other matches (no status change)

- **Codex thread `01a19b15-378d-7c43-8621-44f28e7a0bf4` ("Set up Hamza's Windows PC") and `thread_history_1.sqlite`:** locator only. They mention episode IDs in allocation and continuation notes. For `eef337602077ae09` they also contain an execution-id record dated 2026-11-03T12:25:39Z. No transcript checksum, excerpt or oracle feedback for any selected attempt.
- **Alternate attempts, not the selected transcript:** `eef337602077ae09` has a preserved infra-failure attempt (transcript `20261103T091028739011Z`, 2 steps) and two Codex test fixtures (`20261103T123356711510Z`); the selected attempt is `20261103T130238969306Z`. `60e54649ad151860` has a crash60 checkpoint at step 10 (checkpoint time 2026-11-10T12:06:25Z) from before the selected attempt (started 13:47:23Z). Kept separate; none of their hashes equals a selected result.
- **Claude Code:** the recovery session (`a7576310-a2e9-48fa-98f8-8fc58b13e5f5`), its export and `data/session-transcript-file-recovery-20261114.md` were created after the deletion and contain no transcript checksum. No other Claude Code session on this PC mentions any of the 34 hashes, filenames or execution ids.

## Not searched or inaccessible

- **claude.ai web chat** `https://claude.ai/share/c491f6a4-7738-44c3-87dd-db6a9970c4c8` (the pre-recovery chat): it needs a signed-in claude.ai session, which I did not attempt. Someone with access should search it for 64-character hashes, `Get-FileHash` output or `SOURCE_RUN_HASHES` lines.
- **Claude desktop app data** (`Claude-Data`, `Claude`, `Claude-3p`, Roaming, Packages): readable files searched, no hits; 47 files locked or protected by the running app (cache data files, cookies, LOCK files, user hives) and two VM disks (8.8 GB and 0.6 GB) were not read. Server-side claude.ai history is not stored locally in a searchable form.
- **Codex:** 41 zstd-compressed session logs (dated 2026-05-09 to 2026-10-28 by name; all predate the 3 to 13 Nov attempts) were not decoded, and the app's archived-thread view was not opened.
- **Other machines:** Immad's PC, the 5080 PC and Kaggle uploads are outside this PC.

## Files

- `PROVENANCE_ADDENDUM.csv`: one row per episode (34): ids, run, execution id, transcript filename, recovered hash and size, status before and after, historical hash and source, corroboration, locator counts.
- `PROVENANCE_SOURCES.csv`: one row per source with date, source-file hash where applicable, what it establishes and caveats.

The retained private copies and their hashes are unchanged from `SHA256SUMS.txt`.
