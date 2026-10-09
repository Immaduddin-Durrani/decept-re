# Saved-progress Nemotron continuation

The user-reported v2 failure was not an 800-second API timeout. The runner
completed its two saved episodes in 867.83 seconds. Six format probes, the
two-turn binary-feedback probe and 21 isolation checks passed. Pilot-001 reached
its malformed-JSON limit after ten steps, including incorrectly escaped nested
quotes. Pilot-002 reached an adapter admission guard after twelve steps, not a
model failure. Neither submitted an answer. The wrapper then raised on the
excluded infrastructure row, making the notebook appear failed.

Only the small results ZIP and log were retrieved through the isolated project
account after the user reported failure. `notebooks/nim-v2-resume.zip` preserves
the original public reports, histories and checkpoints. Its second episode
spent 44,472 tokens and 52.59 agent seconds; 4,680 tokens and approximately
247 seconds remain. The completed first episode remains unchanged.

The guarded single notebook defaults to `RUN_MODE="continue"`. It authenticates
the old archive and original public binaries, verifies the exact reviewed
read-only guest command sequence, rebuilds private oracles on the trusted host,
and boots fresh isolation. Only the second episode is migrated, with saved
messages, step count, tokens, submissions and spent wall time. The new config
and episode identity explicitly record policy changes and parent identity.
This is a diagnostic migration, excluded from pooled study comparisons. It
does not silently resume an ordinary same-config experiment. `RUN_MODE="fresh"`
instead starts a separate two-target diagnostic with fresh task budgets.

Version 3 uses only public tokenizer assets from immutable NVIDIA repository
revision `2dc98e2afe4face0e4ce40972a915c45368bd34a`, authenticated by provenance
and member hashes. About 17 MB of public assets are fetched directly from that
immutable NVIDIA revision and checksum-verified before use; Kaggle rejects
notebook source over 1 MB, so the tokenizer cannot be embedded. The repository
retains a 2.8 MB compressed copy for offline regression. No dataset attachment
or weights download is needed. Local template/token counts match
all 30 archived provider prompt counts exactly. The last blocked fitted prompt
counts 3,857 tokens instead of the 7,395-byte estimate. New admission uses the
local count plus 64 tokens of margin, drops complete oldest rounds if required,
and reduces completion allowance below its 1,024-token maximum near the budget.
Provider usage remains the actual charge; discrepancies beyond the margin stop
as infrastructure errors, with the observed usage recorded separately.

The adapter requests `guided_json` using the pinned tool schema and tests a
command with nested quotes before VM setup. NVIDIA documents this mechanism for
self-hosted NIM; support/enforcement on this hosted endpoint remains unverified.
Unsupported fields or invalid JSON fail the cheap live gate. Strict parsing
remains mandatory; malformed old commands are never guessed or executed.
An admission-only episode stop remains excluded and is reported without making
the whole completed notebook fail. Genuine API/infrastructure faults still stop.

The shared isolated runtime now includes file, ls, which, head and od, their
declared libraries and file's magic database, with a fresh-VM tool check.
Isolation and host-only private oracle boundaries remain unchanged. Source,
runtime overlay, tokenizer, schema, counter, mode and parent archive enter the
versioned identity. Small tokenizer dependencies are pinned in requirements.txt
and in the self-contained runner.

Old outputs contained no reusable VM kernel/images, so setup cannot be recovered
from that run. New runs save authenticated public base kernel/image assets under
`recovery/` on Kaggle. These are excluded from the small reports ZIP and should
not be downloaded locally. Mount-and-validate reuse of those assets is future
work; no cross-session guest RAM or mutated filesystem restoration is provided.

Open the [private CPU notebook](https://www.kaggle.com/code/zalzalakhan/decept-re-nemotron-super-b0-capability-check),
enable the `NVIDIA_KEY` Kaggle Secret and set `APPROVE_RUN=True`. Keep Accelerator
None and Internet On. Upload defaults to False and starts no inference/setup.
Estimate 10–18 minutes; 30-minute scheduling budget, 90-second API timeout, no
retries, maximum 60 requests/150,000 new all-scope tokens. The scheduling budget
is not a platform-wide hard kill switch. Original 300-second/24-turn/49,152-token
task limits apply cumulatively across the continuation. The user monitors.

Download `nim-b0-results.zip` from the printed output folder after completion
or failure. It includes the preserved parent archive, continuation manifest,
migrated checkpoint, provider usage audits, requests/responses and task results.
Only an oracle-accepted submission demonstrates a solution. Offline checks and
deployment do not establish live hosted compatibility or capability; study
remains unfrozen.

## Completed continuation review (2026-10-10)

The user-reported successful run completed in 600.46 seconds. Seven format
probes, including nested quotes, the binary two-turn API probe and all 22
isolation/tool checks passed. Ten requests used 10,948 new tokens; all ten local
prompt counts matched provider counts exactly. Valid JSON samples do not prove
universal hosted schema enforcement.

The first parent result remained unchanged. The second resumed at step 12 with
4,680 tokens left. One valid `readelf -x .rodata program` call cost 4,348 input
plus 29 output tokens, leaving 303. Cumulative episode usage was 48,849/49,152
at step 13. The protected minimum next prompt needed 488 tokens locally, or
552 with margin. The next request could not fit and stopped, correctly excluded
as an adapter stop. There were no submissions or new solving demonstrations.
This was remaining cumulative-budget pressure, not a 16K context limit or timeout.

Only the 254,840-byte, 74-member reports ZIP and console were retrieved after
the user reported completion. The preserved parent archive is unchanged. A public
kernel/base-image recovery manifest is saved on Kaggle; large assets were not
downloaded or independently verified locally. Cache restoration remains future
work. The next experiment is the separate fresh
[diagnostic matrix](nim_diagnostic_matrix.md), with no inherited task budgets.
