# Reviewed connection-retry calibration continuation

The user authorizes preparation only. Tier 1 and Cues remain paused. The assistant has not launched this continuation, a VM or any provider request.

## Evidence and cause

Run b7c5cf72ed0641edb8d5f932f4f53604 completed Super cal-budget-009 correctly on its first submission at nine turns. Its result, checkpoint, configuration and transcript are retained byte-for-byte under their original identity. The next Super program, cal-budget-002, ended after ten completed turns when request11 raised RemoteDisconnected after about135seconds. This is infrastructure NA, not a model failure. Existing code retried selected HTTP errors and timeouts, but not this connection class. The reason the remote server disconnected is unknown; no unsupported attribution to rate limits, RAM or model capability is made.

New connection_retry.py is a prospective fork of the sealed retry policy. It retries only RemoteDisconnected, ConnectionResetError, ConnectionAbortedError and BrokenPipeError, at most twice per complete call. These share the original four-total-retry ceiling with HTTP429/500/502/503/504 and the single timeout retry. Requests retain300seconds; delays15/30/60/120seconds, total backoff at most300seconds and the shared three-second pacing gate apply to every attempt. All attempts are write-ahead accounted. Every unknown-usage attempt retains a full20,480-token reserve. Authentication, certificate, schema, context/admission and other unclassified failures are not silently retried. Exhaustion stops and preserves NA for another review.

## Checkpoint and workspace recovery

The old infrastructure row, checkpoint, raw transcript and stopped snapshots stay intact. The snapshot predates the last ten turns, so this continuation does not claim an exact RAM restore. The exact unredacted raw transcript is checked against the checkpoint using the original saver redaction rule. Only the derived continuation identity changes; messages, ten completed turns, reported token counts and submissions remain the historical ones. Provider reasoning history is restored from saved responses.

All ten historical commands were reviewed. Nine only read the target/metadata; they are not replayed. Ghidra produced workspace artifacts. One fresh guest regenerates those artifacts by executing ghidra-decompile once, with no provider request, and its complete output must equal the saved successful output exactly. Mismatch stops before further model calls. This restores the observed analysis files rather than claiming exact incidental invocation directories, process state or Java caches. Setup and recovery time are charged against both remaining episode time and campaign time. Original model responses and result-producing submissions are never replayed.

The resumed episode begins at10turns,31,067 input plus5,214 output tokens,20,480 unknown-usage reserved tokens and508.422seconds of prior episode time. Before reconstruction overhead it has38turns,1,043,239 cumulative tokens and10,291.578seconds remaining. No format repairs or submissions occurred in the ten historical turns. Client request numbering starts after the failed request11; token accounting and reasoning history continue. Exposure diagnostics from the new execution cover the resumed segment; historical baseline evidence remains in the original result. This is a reviewed infrastructure recovery, not an independent fresh trial.

## Campaign preservation

Carry34requests,93,248reported tokens (20,408reasoning tokens are a subset) and102,400unknown-usage reserved tokens. Prior campaign6,240.327seconds plus60seconds of review reserve are charged. Remaining allowance:425,699.673seconds (about118hours15minutes),14,396requests and66,804,352reported-plus-reserved tokens. The120-hour /14,430-request /67-million-token ceiling does not change.

The first solve is copied and hash-checked under its original config and adapter identity. It counts as one completed slot and is skipped by the new model loop. The interrupted slot resumes under an explicitly related new transport identity; its original NA row remains as infrastructure evidence. There are59slots left to finish, including this partial episode. No convenient first outcome is rerun or relabeled. The descriptive report discloses mixed transport revisions; no untouched common-settings claim is made.

Reuse the360verified artifacts, canonical bases, six original serving replies and measured600-second host/guest preflight. The reused preflight keeps its actual measured configuration hash; acceptance under the new connection policy is recorded separately. No repeated245-second probes or invented new measurements. Every new episode still verifies isolation, target identity and pristine correct/wrong controls. Preserve one live TCG guest, host-private full-state handoff,48turns/180minutes/1.1Mtokens,20,480context/8,192generation, three submissions/two repairs,600-second analysis tools, private scorer caps, memory/commit guards, disk checks and strict owned-process cleanup.

Original sources and sealed plans are never edited. New v10 plan, source archive, manifest identities, review and ancestry receipts document this prospective amendment. Startup requires16GiB free and another pair requires10GiB. After transparent NTFS compression preserved all logical hashes but did not establish enough headroom, the user explicitly authorized verified archival of stopped snapshots. Four historical qcow2 snapshots are now stored exactly in data/storage-archive/stopped-calibration-snapshots-20261019. Full reconstruction of every snapshot matched its original hash before originals were removed. All results/checkpoints/ledgers stay in place. A narrowly scoped adapter lets old sealed integrity checks read the exact archived bytes; ordinary missing protected files still fail, and original seals are not rewritten. The new review pins archive contents and original snapshot hashes. D now has about17.63GiB free; the startup guard remains enforced.

## User deployment

```powershell
& 'D:\Comsec\Project\scripts\resume_and_monitor_budget_calibration_connection.ps1'
```

The script starts only this bounded Clean continuation, then monitors it. Repeated invocation monitors the same owner and cannot reset budgets or replay a terminal run. Ctrl+C closes the viewer only.

Offline validation covers old-policy reproduction, two-connection retry exhaustion and mixed retry ceilings, permanent-error exclusion, write-ahead accounting with the actual pacing wrapper, exact saved checkpoint/history and first-result copies, positive/negative workspace-output verification, and the actual harness running only the remaining38turns. Runtime guest reconstruction and provider availability remain user-run checks.
