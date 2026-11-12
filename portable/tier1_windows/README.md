# Shared Windows setup for Tier 1

This is a separate entry point. The original `run_tier1_emh_window.ps1`, Muse
recovery, existing `.venv`, frozen files, completed results and current run are
unchanged. This release retains all 30 programs, 900 assignments and 24 turns.
It does not reduce the study or implement Mac support.

## Teammate setup

1. Install **Windows x64 Python 3.12**, Git, and **QEMU for Windows** yourself.
   QEMU must include `qemu-system-x86_64.exe` and `qemu-img.exe`. The reference
   machine uses QEMU 11.1.0. Different builds require a fresh successful VM gate.
   No NVIDIA GPU, Docker, compiler or separate Linux installation is required.
   Allow roughly 20 GB free disk; 16 GB RAM is recommended.
2. Clone this private repository using your own collaborator access.
3. From the clone, run:

   ```powershell
   .\scripts\setup_tier1_windows.ps1 -QemuDirectory 'C:\Program Files\qemu'
   ```

   If Python is not registered with `py`, add `-Python 'C:\path\python.exe'`.
   Setup creates its own environment under `data/portable-windows/venv`, installs
   the pinned packages, downloads the two release archives and verifies their
   checksums. No model call or VM is launched by setup.
4. Fill your own `NVIDIA_KEY` and `BACKUP_NVIDIA_KEY` in local `.env`. Only `NVIDIA_KEY` is required; a distinct `BACKUP_NVIDIA_KEY` is optional.
   With one key, the bounded timeout retry uses that same key. Keys never
   enter Git or the Linux guest.
5. Qualify this PC explicitly:

   ```powershell
   .\scripts\qualify_tier1_windows.ps1
   ```

   Type `QUALIFY THIS PC`. This checks actual guest isolation, correct/wrong
   oracle scoring, full-state park/restore and cleanup, then 6 streamed API probes per configured key; these are
   serialization checks across the three models. These are not
   capability outcomes. The VM phase has a two-hour supervisor ceiling and the
   hosted probe phase a one-hour allowance. No study episode starts here.
6. Get your assignment JSON from the coordinator and run:

   ```powershell
   .\scripts\run_tier1_windows.ps1 -Assignment '.\worker-02.json' -Hours 12
   ```

   Type `AUTHORIZE PORTABLE WINDOW 12.00H`. Subsequent windows skip completed
   local assignments. Original budgets, streaming limits, pristine oracle,
   one-active-VM rule and no-model-substitution policy are retained. A full
   episode reservation can end admission about 3.4 hours before the window ends.
   Any infrastructure NA or uncertain interruption halts for reviewed recovery.

For expired hosted checks, run `qualify_tier1_windows.ps1 -Mode Streaming`.
For status, run `run_tier1_windows.ps1 -Status`. Create `STOP_REQUESTED` in the
worker output directory to stop after the current episode; remove it explicitly
before resuming. The default output is `data/portable-windows/worker`.

### Browser download alternative

If automatic GitHub authentication is unavailable, download these files from the
private repository's **tier1-windows-assets-v1** Release in your logged-in browser:

- `tier1-windows-assets-v1.zip`: prebuilt tasks, Linux guest bases/kernels, pinned
  text tokenizers and manifests. About 1.18 GiB. No model weights.
- `tier1-windows-controls-v1.zip`: small team-only pristine-oracle controls.

Then pass both local paths:

```powershell
.\scripts\setup_tier1_windows.ps1 -QemuDirectory 'C:\Program Files\qemu' `
  -AssetsZip 'C:\Downloads\tier1-windows-assets-v1.zip' `
  -ControlsZip 'C:\Downloads\tier1-windows-controls-v1.zip'
```

The Linux guest files are the operating environment inside QEMU, including the
reverse-engineering tools and isolation/scoring code. They are necessary study
assets, not a bundled Windows QEMU or Python installation.

## Coordinator: split work without duplicate episodes

For the agreed **Immad 60% / teammate 40%** split, let the current unrestricted
12-hour window finish first. Then, on the original PC, run:

```powershell
.\.venv\Scripts\python.exe -B .\scripts\split_tier1_60_40.py
```

This assigns 18 whole programs (540 total episodes) to `worker-01` and 12
(360 episodes) to `worker-02`, with 6/4 programs per difficulty. Every program
touched by the original window stays with Immad. Already attempted episodes
count toward his 540 and are excluded from executable assignments. The script
refuses while the supervisor owns its lock or a claimed episode is unresolved.
It does not change, interrupt or launch the active run. If the current run
touches too many programs for the whole-program split, it requires review rather
than silently reallocating prior work. `--preview` is safe during the window.

Outputs are in `data/team-assignments-60-40-v1`. Share only `worker-02.json`
with the teammate; keep `worker-01.json` for Immad. After finalizing, leave the
original campaign's `STOP_REQUESTED` file in place and use assigned portable
workers for subsequent windows. Existing results remain in their old folders;
collect them alongside subsequent worker results. Do not use the generic equal
split command below for this 60/40 handoff.

Stop the unrestricted historical window **gracefully** before distributing work.
Do not run it alongside assigned workers: it still owns the full historical
manifest. Assignment generation refuses while this checkout's supervisor lock
is held. An assignment is an ownership decision, not a separate scientific study.

After portable setup on the coordinator's PC:

```powershell
.\data\portable-windows\venv\Scripts\python.exe -B -m portable.tier1_windows.assignments `
  --workers 3 --output '.\data\team-assignments-v1' `
  --existing-ledger '.\data\tier1-campaign\emh30x1-v1\CAMPAIGN_LEDGER.json'
```

Share each worker's JSON through your private team channel. Whole programs stay
on one PC across all models and conditions, with tier load balanced. Programs
already started remain assigned to worker-01, which must be the original PC.
Completed, claimed, interrupted and infrastructure-NA cells are reserved, never
silently replayed; original results and the reviewed Muse continuation remain
in their existing outputs. Do not regenerate assignments after work has begun.

Each window records actual host, QEMU binary/version and source binding alongside
results. Scientific assignment IDs stay those of the canonical original freeze.
The portable gate does not copy a passed VM or API gate from another PC.

Full results are in each worker's `runs/<window>/RESULTS_V2.jsonl`. Collect copies
through the private team channel. The collector validates manifest membership
and rejects duplicates rather than selecting whichever result is best:

```powershell
.\data\portable-windows\venv\Scripts\python.exe -B -m portable.tier1_windows.collect `
  --results '.\worker1-results.jsonl' '.\worker2-results.jsonl' `
  --output '.\data\combined-results-v1.jsonl'
```

This collects evidence; it does not relax the primary analysis requirements.
Serving-version changes, incomplete datasets and resumed/NA rows require explicit
review. In particular, the separately recorded Muse recovery remains labelled
`resumed=True`; it must not be silently relabelled or counted twice.

## What lives in Git

Only code, dependency lists, download checksums, instructions and the roughly
1.3 MB **source-only** qualified-runtime archive. That archive contains the exact
qualified Python harness and host-helper sources, including files missing from
or different in the editable worktree. `qualified-runtime.json` lists every
member and its hash. It is extracted locally; old checkout paths are not needed.

Large study assets live in GitHub **Release attachments**, outside Git history.
QEMU, Python, installable libraries, API keys, model weights, per-run images,
VM snapshots, environments, results and transcripts are not committed. All local
installation/runtime data stays under the already ignored `data/` directory.
The oracle controls require the same private repository access as the release.

## Maintainer checks

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests/test_tier1_windows_portable.py
```

The producer-only exporter uses the retained original freeze to prepare an
allowlisted distribution. Teammates do not need the historical preparation tree.
An offline relocated-clone check verifies all 300 binary hashes, representative family payloads, tokenizers,
source isolation and unchanged prompts/limits without a VM or model call. A real
new Windows PC still must pass the explicit VM and streaming gate before episodes.

## HTTP 502 and optional backup amendment (2026-11-02)

NVIDIA_KEY alone is supported. A backup key is optional; do not share keys.
All three models use at most three transport attempts per turn, with 15/30-second
backoff for HTTP502 and at most one timeout recovery. A distinct backup is used
for timeout recovery when available; otherwise the primary key is reused.
All attempts retain the same model, request, seed, remaining time and cumulative
token accounting. Other errors halt for review. No completed episode is replayed.
SOURCE_AMENDMENT.json binds the original release code hashes to the updated
source hashes, avoiding a second upload of unchanged large assets. Each host
records the amendment and credential count; fresh qualification is required.

## Empty-stream recovery amendment (2026-11-02)

A genuine HTTP200 stream containing zero bytes and no chunks/usage is now
retryable within the same three-total-attempt ceiling and15/30-second backoff.
Partial streams and malformed model answers are not classified as empty.
All budgets and unknown-usage reservations remain cumulative. After git pull,
rerun qualification with qualify_tier1_windows.ps1 because the source binding
changed. Preserve any existing failed qualification/results. No asset redownload
is required for an existing successful installation.

## Premature-stream amendment (2026-11-02)

Both PCs use the same bounded policy for future windows: up to three total
transport attempts, with15/30-second backoff on explicit premature EOF or
connection reset before stream completion, as well as existingHTTP502/empty
handling. A partial fragment is evidence only and is never executed or added
to the conversation. Malformed frame JSON and other ambiguous contract errors
still halt. Every attempt consumes the original remaining time/token budget.
No retry occurs on successful responses. Pull main and refresh both qualification
gates between windows; source binding changes invalidate older receipts.
Hamza must prepare his interrupted episode recovery locally from its saved
checkpoint, workspace and accounting; no generic ledger reset is authorized.

Original PC: keep an active sealed recovery running unchanged. Subsequent normal
assigned windows use scripts/run_tier1_assigned_stream_window.ps1 withworker-01
andHours12, after the current window exits. It shares the portable retry adapter.
Never use this normal launcher to bypass a held infrastructure-NA episode.

## Four-attempt policy (2026-11-02, supersedes earlier attempt counts)

All three models on both PCs now use at most four total transport attempts per
turn for the existing explicitly retryable transient failures. With two distinct
keys the order is primary,backup,primary,backup; with one key all attempts use
that key and waits60seconds before each retry. Two-key backoffs are15,30,60seconds.
All waits are within original remaining time/tokens.
After four failures halt as infrastructureNA and preserve the checkpoint.
Nonretryable errors still halt immediately. Successful responses are not retried.
Pull main and refresh qualification between windows; original frozen budgets,
prompts, model roster, scoring and assignments are unchanged. Additional attempts
consume budget; they never grant extra model turns.

## VM handoff amendment (2026-11-02)

The shared adapter permits up to600seconds for snapshot stop/save/verification,
bounded by the existing episode deadline; control connection remains capped at120s.
It emits phase events and a park receipt on success/failure. It never retries an
uncertain save/load or activates a second VM before the previous process exits.
This addresses the observed120s handoff ceiling; the historical exception was
not retained, so that exact historical cause remains inferred. Real VM qualification
is mandatory after pulling this amendment. No model/turn/token/scoring budgets change.

Original PC: run tools/route_screen/check_vm_handoff.py --run --confirm
"QUALIFY VM HANDOFF" first (VM-only,zero hosted model calls), then the reviewed
resume_tier1_pending_window.ps1 command. The pending Mistral candidate is scored
once through the pristine oracle, using its saved completed response and already
queued submission. No model request or solver/shell analysis replay precedes that
score. If accepted, the episode completes; otherwise the normal remaining-turn
loop can continue with the restored original workspace and remaining budget.
The originalNA stays retained and the continuation remains resumed=True.

## Planned completion milestones (2026-11-02; D-214)

Prioritize nested sets of complete programs, each with all 10 conditions and all
3 models (30 episodes). Milestones are reporting targets, not power guarantees.

| Programs | Episodes | Target easy / medium / hard |
|---:|---:|---:|
| 15 | 450 | 5 / 5 / 5 |
| 20 | 600 | 7 / 7 / 6 |
| 25 | 750 | 8 / 8 / 9 |
| 30 | 900 | 10 / 10 / 10 |

**Deferred until the current 12-hour window finishes:** review both workers' status,
select nested program membership using a documented rule independent of observed
outcomes, and validate feasibility against existing ownership. Reorder remaining
assignments while keeping Immad's 540 and Hamza's 360 owned episodes unchanged.
Preserve every completion and any interrupted checkpoint or pending submission.
Then update and validate assignments, push to main, and notify Hamza to pull between
windows. Current assignments and active runs are unchanged. No automatic launch,
background follow-up, or result-based stopping is authorized by this plan.

## Milestone schedule activated (2026-11-03; D-215)

`portable/tier1_windows/MILESTONES.json` defines nested 450/600/750/900-episode
sets (15/20/25/30 programs; E/M/H 5/5/5, 7/7/6, 8/8/9, 10/10/10).
Membership uses ascending immutable program ID within each tier, independent of
outcomes. Each program includes all 30 model/condition cells. Both updated runners
sort existing owned cells by this schedule, preserving their original within-program
order and skipping completed cells from their local ledger. Ownership and assignment
JSON hashes stay unchanged: Immad540/Hamza360. No merged progress is inferred:
Hamza's actual completed count must be checked on his PC. Do not recreate his ledger
or replace his assignment. Nested totals are combined milestones across both PCs,
not per-worker authorization; confirm both workers' program completion before claiming
any milestone. Neither worker is automatically stopped at a combined milestone.

Windows now allow4..18 hours; per-episode24turns, token/time budgets and timeout/retry
settings remain unchanged. Source changes require matching portable qualification
receipts; Hamza pulls between windows and reviews any locally sealed recovery binding.
Original-PC reviewed recovery: `scripts/resume_tier1_milestone_window.ps1` resumes
Muse ca9c7df6d3aebc7a from17 completed turns, restoring only verified3077-byte saved
Ghidra output;7turns remain. Preserve28completedresults,31priorAPIattempts,
128919reportedtokens,286720unknown-tokenreserve and5011.969spriorwall. The user
explicitly authorizes another bounded recovery cycle after the previous four attempts
were exhausted; this is a reviewed continuation, not an automatic fifth attempt.
The successful diagnostic is excluded from academic responses/results. Original NA,
resumed flag and linked resolution remain; resumed outcomes need amended analysis.
No assistant qualification, VM, provider probe or study launch is authorized here.

## Retry backoff amendment (2026-11-03; D-216)

Supersedes earlier delay values only: four attempts maximum, two keys P/B/P/B
with30/60/120-second waits; one key with60/60/120-second waits. This applies to
all three models on both Windows PCs. Recognized transient failures are unchanged.
Waits consume original episode time; attempts are refused when remaining budgets
cannot fit. No change to180s first output,60s inactivity,900s absolute timeout,
24turns or token limits. Success on the first attempt adds no waiting.
Preserve all assignments, completed results, checkpoints and unknown-usage charges.
Pull between windows; sourcebinding changes may require qualification refresh.

## HTTP timing instrumentation (2026-11-03; D-217)

Shared study clients save `api/*-transport.json`: grouped DNS/TCP/TLS connection,
upload and response-header wait timings, effective socket timeout and exception type.
No credentials, headers, payloads or exception messages are included. DNS/TCP/TLS
are not individually separated; header delays alone do not prove server queueing.
Saved-Muse diagnostics use the same traced opener and save `transport.json`.
Existing timeouts/retries/TLS verification remain unchanged. No VM modification.
Original-PC resume now uses `scripts/resume_tier1_trace_window.ps1 -Assignment <existing-worker-01.json> -Hours 18`.
It preserves28completions,17turns,35priorattempts,128919reportedtokens,
368640unknownreserve and5974.032spriorwall;7turns remain. Older one-shot launchers
must not be rerun. Hamza retains his own assignment/ledger/recovery and must review
new sourcebindings and refresh qualification as required after pulling between windows.

## Scoped HTTP500 retry (2026-11-03; D-218)

Both Windows clients retry the exact NVIDIA inference-connection HTTP500 type/detail
recorded in D-218. Other HTTP500 responses still halt. Same four-attempt ceiling,
backoffs, timeouts and episode budgets. A reviewed continuation can carry an already
spent attempt into the shared ceiling; the offset applies only to its first turn.
Original-PC `resume_tier1_500_window.ps1 -Assignment <worker-01.json> -Hours 16`
continues Muse f67ea3f6650fd862 from8turns (16left), preserving39completions,
9priorrequests,47436reportedtokens,20480unknownreserve and506.797spriorwall.
Its failedprimary request counts as attempt1; at most3additional attempts remain.
No persistent workspace writes occurred;restore no files and replay no analysis.
Original NA and resumed provenance remain. Hamza keeps his own ledger/assignment,
pulls between windows and reconciles his recovery sourcebinding/qualification.

## Alternating remaining blocks and HTTP404 recovery (2026-11-03; D-219)

The existing milestone program membership and540/360 ownership are unchanged.
Within each milestone increment, program blocks now alternate easy/medium/hard,
skipping completed cells. Assignment JSONs/checksums are unchanged. Hamza's original
worker-02 executable first20episode IDs retain priority and their exact order;
his existing ledger determines which are already done. Never reset/recreate it.
This prefix is an explicit scheduling exception, not extra work or new ownership.
Combined milestones still require all selected programs to be complete on both PCs.

Shared clients retry HTTP404 using the same endpoint/model, within the existing
four-attempt ceiling and30/60/120s(two keys) or60/60/120s(one key) waits. No model
substitution, timeout changes or budget reset; exhausted/other errors halt.
New original-PC launcher:`scripts/resume_tier1_404_window.ps1 -Assignment <worker-01.json> -Hours 7`.
It preserves75completedresults and Muse6835cdd62fa6601b/eval-emh-08/A-runtime-neutral
checkpoint3 (21turns remain),5priorrequests,5073reportedtokens,40960unknownreserve,
100.875spriorwall. Two attempts already spent on turn4;only2more P/B allowed.
No persistent workspace writes occurred;fresh guest retains transcript,no analysisreplay.
Keep originalNA/resumed provenance. Pull between windows;Hamza reconciles his local
recovery/sourcebindings and qualification without changing assignment or completions.

## Planned pause/resume and shared progress (2026-11-03; D-220)

Supersedes the full-episode admission reserve. User selected the safer soft-window
policy and allowed a15-minute cutoff. No new episode or model turn starts after
that cutoff; an in-flight turn finishes before the pause, including its current
retry/tool work. This may overrun the nominal window. The existing episode budgets
still bind; an emergency supervisor ceiling allows at most11730s beyond nominal
end for completion/snapshot cleanup. This is a safety ceiling,not expected waiting.
An exact wall-clock stop is not promised. No API timeout,turn cap or token cap changes.

New shared `pause_runtime.py`/`pause_state.py` preserve full isolated analysis/oracle
VM snapshots,RPC sequence/startup state,conversation/submissions,client reasoning
history,reported usage,unknown reservations and consumed active episode time.
Restore uses fresh transports seeded from hash-verified snapshots,not command replay.
Offline gaps do not consume active episode time. Snapshot saving does consume it.
Paused cells are neither completed nor model failures;they run first next window.
Completed results remain skipped. Preserve all85completions and their hashes.
Failures during save/restore remain review-required;no promise against disk loss,
memory stops,power failure or missing snapshots. Do not delete paused-state bundles.
Planned pause provenance is explicit;analysis must distinguish it from historical
infrastructure-recovery continuations rather than blindly excluding all resumed rows.

**Required before first use:** user-run realVM gate,zero model calls. Original PC:
`python -B tools/route_screen/check_pause_resume.py --run --confirm "QUALIFY PAUSE RESUME"`.
It tests new-transport restore,unchanged boot IDs/files,analysis/oracle isolation and
pristine scoring/cleanup. Both runners reject starts without a current passed gate.
Hamza's updated VM qualification includes the same test;his binding requires fresh
VM/stream qualification. Offline tests passed;live gate has NOT been run by Codex.
After that gate passes,original PC uses `scripts/run_tier1_pause_window.ps1` with
its existing worker-01 assignment and requested hours. Same launcher resumes planned
pauses;never rerun an already-consumed historical one-shot recovery launcher.

Shared progress: `docs/team-progress/SUMMARY.json` and immutable dated snapshots
under worker-01/worker-02. `scripts/tier1_team_progress.py` exports ledger status,
counts,saved turn counts,assignment identity,timestamp and ledger hash without
secrets or private answers. Merge rejects config/ownership overlap. Initial shared
summary has only Immad's85completed/455pending;Hamza is explicitly missing until his
agent publishes an export. His last15completed count is not silently treated as current.
Assignments and runtime ledgers remain authoritative and unchanged;Git is not a
synchronized claim service. After each finished/paused/interrupted window,the local
agent exports its snapshot,merges latest available peer reports and pushes only
progress files. Pull code only between windows;reconcile sealed recoveries before use.
See docs/team-progress/README.md. No background automation or workload was launched.

## Pending per-worker alternation correction (2026-11-03; D-222)

After the current window finishes,alternate remaining easy/medium/hard program
blocks independently per worker within the existing milestone sets. Preserve
540/360ownership,assignment identity and disjoint episode sets. Reconcile both
PCs' actual progress at application time,including completions since this note;
retain paused/interrupted checkpoints and pending submissions. Never replay
completed work. Hamza's original first30executable episodeIDs retain order and
membership,using the originalworker-02 assignment (supersedes first20 protection
when applied). Completed prefix IDs stay completed. Current schedule and active
runners are unchanged;this is pending work,not an automatic background action.

## Muse240 and next-window infrastructure deferral (2026-11-04; D-224)

Shared policy on both PCs:Muse initial headers/meaningful-output timeout240s;
Super/Mistral180s. Inactivity60s and absolute900s unchanged. Each client's reader
uses a private policy copy;Muse does not alter another model's timeout. Probe
backup188sheaders/193sfirstoutput/194sfinish motivated the bounded amendment.

After4exhausted attempts for a recognized transient failure,the actual worker
saves verified full VM state/checkpoint/client usage and marks deferred_infrastructure.
It continues the next owned episode and never revisits that cell in the samewindow.
Nextwindow deferred work runs first,with at most4new attempts per turn within the
remaining original episode allowances. Prior wall time,tokens,unknown reservations,
attempt history and originalNA remain retained;no reset or model substitution.
Unrecognized errors,uncertain RPC/VM state or failed snapshot saving still halt for
review. Deferred cells are pending infrastructure work,not solved/unsolved academic
observations;queue exhaustion with deferrals is not campaign_complete. If original
budgets are exhausted,the cell remains deferred for explicit review rather than
receiving extra allowances or being counted as a model failure.

RETENTION:never delete deferred-state/paused-state bundles,their PAUSE.json receipts,
checksums,conversation/submission checkpoints,API/accounting/error/transport records,
required binaries/bases/kernels/tokenizers or recovery provenance. Preserve both
isolated VM images and RPC state. Shared assert_disposable rejects all continuation
bundles and unfinished run paths;all future cleanup must consult the latest ledger
and this guard. Bundles are not expendable scratch. Keep completed source evidence
for the paper;no automatic continuation-bundle garbage collection is implemented.

OriginalPC reviewed continuation:muse-defer240-v1,episode8233df972dde5326/Muse,
eval-emh-01/A-runtime-misleading;4completedturns,20remaining. Preserve92results,
9priorrequests,7276reportedtokens,102400unknownreserve,1638.25spriorwall.
All4completed commands were reads/target tests,no persistent writes;fresh isolated
guest keeps exactcheckpoint,no analysis replay. Diagnostic responses are excluded.
OriginalPC user sequence:check_pause_resume.py VMgate;qualify_tier1_defer.ps1 (additive
shared-client qualifier;original frozen qualifier retained);resume_tier1_defer_window.ps1 -Hours8.
Both bindings require refresh;no assistant VM/API/qualification launch.

Export progress after finished/paused/interrupted windows. Shared progress exporter
recognizes deferred_infrastructure and saved turns;Git summaries are snapshots,
not automatic synchronization or runtime claims. Ownership540/360 and all assignment
hashes remain fixed;Hamza's report stays unknown until he publishes current evidence.
D-222per-worker queue alternation remains pending and is not applied by this change.

Compatibility:982d414/dea4aec pause receipts remain immutable and explicitly accepted after newVMqualification;other unknown bindings fail closed.

## VM qualification check allowance correction (2026-11-04; D-225)

Extra gate checks activate the required guest under the existing bounded VM deadline
before applying their60-second check timeout. Previously a53-second park plus restore
could consume nearly all of that check allowance. This correction is gate-only;
actual study command/time budgets are unchanged. Preserve failed qualification logs.
Refresh the VM gate before resume;no episode result or saved checkpoint is reset.

## VM receipt publication correction (2026-11-04; D-226)

Gate pointers are refreshed atomically,with previous pointers archived beside the
new report. The024534 original-PC gate actually passed all VM checks and cleanup;
its final pointer publication alone failed. Its receipts were repaired offline from
verified existing evidence,retaining original completion time. No VM retest or API
call occurred. Deferral andMuse240 remain enabled. Streaming qualification remains
required;no gate bypass or fabricated test success is permitted.

## Shared streaming guard amendment (2026-11-04; D-229)
The shared Windows adapter now accepts up to 4 MiB (4,194,304 bytes) of raw SSE
per request for all three models on both PCs. This includes JSON framing and
reasoning fragments; it is separate from the unchanged 8192 generation-token
limit. The original frozen reader remains intact; each shared client uses a
private policy override. Token/context/turn/time/retry/defer settings are unchanged.
Streams exceeding 4 MiB still halt for review; partial commands never execute.

Original-PC recovery super-stream4-v1: cb2ee531050ff610, Super, eval-emh-02,
medium/H_nm. Preserve 103 completed results and six completed turns; resume turn7
with 18 turns left. Keep 42,362 reported tokens, 20,480 unknown-token reservation,
seven prior API requests and 990.532s consumed episode time. Restore only exact
solve.py bytes written by completed turn4; do not rerun the timed-out solver or
other analysis commands. Fresh-guest continuation is flagged, not exact RAM resume.
The failed 1MiB stream and all original evidence remain immutable and retained.

Use scripts/resume_tier1_stream4_window.ps1 -Hours7 for this reviewed original-PC
continuation. It retains the user's explicit current-history/freshness waiver,
older genuine receipt validation (48h at launch), and all VM/integrity gates.
No new qualification pass is claimed. Hamza receives the same 4MiB client policy
when pulling main; his own assignment/checkpoint/recovery and qualification gates
remain local and must not use Immad's episode-specific recovery. Existing running
processes are unchanged; adopt between windows. No assistant live runs launched.

## Super continuation timer correction (D-230)

D-230 | 2026-11-04 | User/Codex | RESTORE-RPC-TIMER
The first Super stream4 continuation stopped before its first model request: the
workspace restore used Proxy.shell(timeout=60), which charged ~208s VM startup
against that60s RPC allowance. This was a recovery-hook bug, unrelated to stream
size, model latency or memory pressure. v2 explicitly activates analysis under
the existing manager deadline, then gives the restore RPC up to60s within that
deadline. No tool/episode timeout is increased. A regression simulates208s boot
and confirms a full60s restore allowance.16 focused offline tests pass.
Keep used v1 seal/claim/code and failed launch evidence immutable. New sealed
super-stream4-v2 continues original cp6 with103results,18turns left,all original
usage/time/unknown accounting,verified solve.py restoration and no command replay.
Failed startup cleanup passed;no API folder,checkpoint,submission or tool result
was produced. Original episode990.532s and failed startup213.094s remain separately
recorded. New launcher: scripts/resume_tier1_stream4_v2_window.ps1;Hours14 allowed.
Existing explicit history waiver remains labeled;VM/integrity gates enforced.
No assistant live qualification,VM,API or study launch. Shared4MiB/8192 unchanged;
Hamza's shared VM/runner behavior and own recovery are unaffected by this hook fix.

## Shared empty-final repair and saved-progress continuation (D-231)

D-231 | 2026-11-04 | User/Codex | SHARED-EMPTY-FINAL-REPAIR
Mistral episode548db7d2d980c528,eval-emh-02/medium/A-names-misleading stopped after
turn15 consumed8192outputtokens (8191reported reasoning) with finish_reason=length
and empty content. Checkpoint retained the empty assistant plus existing parser
repair feedback. On the next call,the pinned Mistral tokenizer rejected the empty
assistant before dispatch. This was a local format-recovery serialization bug,
not timeout,memory failure,context-budget exhaustion or a provider rejection.

Shared retry_client now omits only empty text-only assistant messages immediately
before the existing fixed format-repair request ON THE WIRE. Original checkpoint,
response,reasoning,usage and messages remain unchanged;no invented placeholder,
summary,new instruction or reasoning-as-action. Adjacent user/tool text uses the
existing serializer. A per-request format audit records omitted indices. Nonempty
and unrelated messages remain unchanged. Allthree frozen models use this shared
adapter on both PCs;preserve_reasoning modes are explicitly rejected for this
omission rather than silently discarding preserved reasoning (final roster does
not enable that mode). No limits change:24turns,8192generation,20480context,
1.1Mcumulative,10800s,three submissions and existing repair/retry policies.

Offline tests reproduce the original pinned-template failure and verify the real
shared client can serialize the saved conversation and obtain a mocked valid
repair. Actual harness continuation starts at15 and stops after nine more empty
responses at24,charging every output token without replay. No extra turns or
output reservation granted;no live model/VM/qualification launched by assistant.

Reviewed original-PC recovery:mistral-empty-final-v1,resume turn16;108results and
15turncheckpoint preserved. Retain119009input+34859output=153868reportedtokens,
15priorAPIrequests,zero unknownreservation,zero submissions. Prior wallcharge3210s
is a rounded-up conservative bound derived from saved first SCAFFOLD_CONTEXT and
failed-worker elapsed,not a newly invented original execution receipt. Original
logs retained. Restore seven exact completed heredocs (solve.py,solve2.py,solve3.py,
dbg.py,mitm.py,z3test.py,bench.py) into a fresh isolated guest;do not execute/repair
the scripts or replay commands. Old parked snapshot predates current checkpoint
and is not claimed as exact RAM resume. Retain all unfinished VM/evidence files.
New sealed plan/one-shot claim;used recovery seals/claims stay unchanged.

Original-PC command: scripts/resume_tier1_empty_window.ps1 -Assignment existing
worker-01.json -Hours12;confirmation RESUME ASSIGNED WINDOW 12.00H. Existing explicit
history/freshness waiver remains labeled;older genuine receipt<=48h at launch,
VM/freeze/ownership/integrity gates stay enforced. Hamza must use his own reviewed
recovery and valid local gates,not this episode-specific original-PC launcher.

Shared progress updated:worker-01=108completed,431pending,1interrupted(cp15);
worker-02 latest published snapshot=34completed (not a live remote count). Merge
reports all900owned episodeIDs with zero overlap;ownership540/360,assignments and
milestones unchanged. JSON states explicitly enumerate which IDs are completed.
New completed IDs since previous103-result snapshot: 26e09cb2fb9de764, 30db30069cc991f9, 5fd3782fd4bc3e76, ca0ddc2ad667f1b2, cb2ee531050ff610.

## Prepared three-worker50/15/35allocation (D-232)

D-232 | 2026-11-04 | User/Codex | PREPARED-NOT-ACTIVE | related:D-214,D-219,D-222,D-231
User adds a third Windows PC called5080runner and explicitly revises allocation
to50/15/35:Immad450,Hamza135,5080runner315 of the unchanged900study episodes.
The initial40/30/30 suggestion is superseded. Preserve coordinator first150IDs
in the existing execution order plus all started work;Hamza originalfirst30 plus
all completed/partial work. No completed episode needs a rerun;completed work
counts toward the new owner's total. Keep all checkpoint/tool/file/submission,
reported/unknown usage and elapsed-time state;never transfer unfinished work.

Prepare versioned assignments under portable/tier1_windows/allocations/
team-50-15-35-v1. Old assignments and MILESTONES.json remain unchanged while the
current window runs. New assignment totals exactly450/135/315;per-tier totals
150/45/105 and per-model totals150/45/105 respectively.900unique IDs,no overlap.
135/315 are not whole30-episode programs;Hamza's protected prefix spans10programs.
Allocate indivisible program-condition triplets (allthree models),preferring
whole remaining programs where possible;12programs shared in current candidate.
Allocation uses immutable IDs/capacity/progress preservation,not success outcomes.
Record machine/key variation and shared-program hosting in the paper.

Implement D-222 per-worker easy/medium/hard PROGRAM-BLOCK rotation inside fixed
nested450/600/750/900 membership (15/20/25/30programs;5/5/5,7/7/6,8/8/9,10/10/10).
Hamza's original30prefix remains a legacy ordering exception;completed IDs skipped.
Do not claim milestone completion from raw combined counts alone. Study models,
prompts,selected binaries,24turns,8192generation,20480context,1.1Mtokens,10800s,
submissions,retries,stream cap,pause/defer policies all remain unchanged.

Activation is deliberately blocked until BOTH old windows finish,fresh original
ledger exports<=30min reconcile every completed/partial ID,and old-window retirement
is explicitly acknowledged. Hamza snapshot20261104T173416Z verifies37completedIDs,
including4b17209a968d8aff(Mistral,eval-emh-05,B-runtime-neutral),and checkpoint20
for interrupted5e9b8c172023f457. All remain Hamza-owned. Rebuild candidate if newer
work would transfer. ACTIVATE fails on stale/claimed/mismatched/unreconciled progress.

Per-PC adoption runs under the existing supervisor lock,archives original ledger,
changes ownership-binding metadata only,and preserves every cell entry/results.
Old original assignment is rejected after adoption;portable old-binding checks
also reject the retired assignment. No activewindow/ledger is modified now.
New team_worker entry reuses existing scientific runtime;portable supervise gains
an opt-in allowlisted child module with unchanged legacydefault. Original worker
accepts450 only for registered,activated,adopted ownership;legacy540 path retained.
New code is universal Windows and uses existing downloaded release assets/QEMU/
Python environment;no bundled installers,VMimages,modelweights or new dependencies.

5080runner setup/adoption/qualification/window commands and migration steps are
in docs/team_50_15_35.md. Use own NVIDIA_KEY;backup optional. New entry requires
valid local qualification and does not inherit an old one-window history waiver.
Unreviewed interruptions still block instead of replaying/resetting episodes.
New read-only team_allocation_progress.py exports/merges registered three-worker
snapshots,never mixes old/new ownership. Shared ALLOCATION_50_15_35.json records
prepared targets,protected IDs,known counts and blockers;legacy SUMMARY stays put.
No assistant model/VM/qualification/study launch. New allocation not active yet.

Full setup and migration commands: [team_50_15_35.md](../../docs/team_50_15_35.md).

## Activated allocation and24h windows (D-233)

D-233 | 2026-11-05 | User/Codex | ACTIVE-50/15/35-24H | related:D-232,D-231
Original window ended normally with planned_pause and verified cleanup:14new
completions,122total. Muse9200d711cb3e2653/eval-emh-02/A-algorithm-neutral paused
at19/24turns;five remain. Verified full analysis/oracle pause-bundle hashes and
all122completed result hashes before adoption. No rerun,replay or reset needed.
New completedIDs this window: 548db7d2d980c528, 491b3b9d8548b26a, 6add659d3fdbb8ea, 4ceb8b6154cd16bc, bc89ce8a0194ea7d, da7dd7dfbe47d437, fffe39c242ffdc78, 6766eea49a3b9951, cc7bdd9a2a936351, 074b444d9f17cf3f, 328d580ee30fbb47, 633cd0314328fb8f, 0a9c64ce2256b7ea, 253dd7cbd30499d1.

User confirms Hamza stopped at37completed and held5e9b8c172023f457/cp20 with no
further runs since verified20261104T173416Z export. Activation records explicit
unchanged-worker02 attestation and original timestamp/hash;never fabricates a
fresh export. Freshness exception is explicit and worker02-only,not a global
qualification/ledger bypass. Existing export remains unchanged.
Reconciled candidate with fresh122-result coordinator export;activated fixed
450/135/315ownership and adoptedworker01 locally under lock. Original ledger
archived;all cell entries,122results,cp19/pause bundle/accounting remain intact.
Hamza37completed/97pending/1infraNA retained;5080runner315pending. Shared summary
now159completed,739pending,1paused,1infraNA across900disjointIDs. Worker02counts
are a labeled source-export projection,user-confirmed unchanged;worker03 is a
labeled unstarted allocation baseline. Neither is a fresh remotePC adoption or
qualification claim. Both must pull activation and adopt before new windows.

User changes requested next window14h to24h. Team-only launcher supports4..24h;
24turns/8192generation/context/cumulative/tool/submission/episode-time limits,
request quotas,15min cutoff and safe overrun behavior remain unchanged. Child
worker uses same24h duration. No VM/API/qualification/study launch byassistant.
VM/isolation gates are expired(>24h),and current streamed qualification is not
valid. User must refresh check_pause_resume and qualify_tier1_defer before
run_tier1_team_window.ps1 -Worker worker-01 -Original -Hours24;confirmation
AUTHORIZE TEAM WINDOW 24.00H. Existing single-window history waiver is not carried
into this new team entry point. Resume valid pause first,skip122done,then new
per-worker E/M/H milestone order. Old540/360 commands are now retired.

## Explicit safe-window evidence reuse (D-234)

D-234 | 2026-11-05 | User/Codex | EXPLICIT-SAFE-WINDOW-EVIDENCE-REUSE | related:D-233
User explicitly declines fresh qualification before next24hwindow because prior
window ended safely. Add opt-in -ReuseVerifiedGates/--reuse-verified-gates for the
reviewed originalPC only. Parent and child revalidate last safe planned-pause
summary/cleanup,unchanged shared model transport hash,historical genuine serving
receipt/config/modelIDs/evidence hashes,and original VM report hashes/bindings.
Only freshness is waived;freeze,ownership,paused-state integrity and safety checks
remain enforced. Never write new passing qualification receipts or alter original
timestamps. Default qualification policy is unchanged;otherPCs cannot inherit it.
Window authorization/preflight/summary and newly persisted results explicitly mark
fresh_qualification_waived/current_streaming_qualification_passed=false with source
receipt timestamps. Existing122results and Muse19turncheckpoint stay unchanged.
Offline validations only;no VM/API/probe/study launch. User command:
run_tier1_team_window.ps1 -Worker worker-01 -Original -Hours24 -ReuseVerifiedGates;
confirmation AUTHORIZE TEAM WINDOW 24.00H. No preceding qualification commands
required for this explicitly requested reuse path. Study limits remain unchanged.

Standing user preference (2026-11-05):after a safely closed window with unchanged
configuration,provide launch commands only with verified-evidence reuse;do not
require routine qualification reruns. Reuse selects the latest prior window and
rejects failed/unfinished/unclean predecessors. Parent/child run folder is pinned
through the inherited process environment. First-time PCs and material changes
retain their own validation requirements. No study budget or completed state changes.

D-235 | 2026-11-07 | User/Codex | REVIEWED-REMOTE-DISCONNECT-CONTINUATION
User reports internet outage caused Muse636a0f259e48b147 request20 RemoteDisconnected
before response headers.23completed turns remain saved;failed request consumed no
model turn. Resume same pending turn24,not turn25 or fromstart;one model turnleft.
Carry outage attempt as1of4transport attempts,26totalpriorrequests,175315input+
5661output=180976reportedtokens,61440unknownreservation,3543.923spriorwall.
All174completed results pinned and unchanged. Preserve original failure/checkpoint,
accounting/tool evidence,old VM snapshots and previous plannedpause bundles.
Fresh isolated guest restores complete3192byte decompiled C from completed read;
no analysis replay. Ghidra internal project/log not restored;freshguest limitation
recorded in sealedplan and requires amendedanalysis. Shared adapter now recognizes
exact RemoteDisconnected as transient with existing max4/backoff/defer policy;
no broad malformed-response retry. Limits/prompts/models/binaries unchanged.
24offline focused tests pass;sealedparent routing/gate validation requires no live
API/VMchecks. New explicitoriginalPC -ReviewedDisconnect wrapper retains existing
user-authorized historical-gate reuse with honest waivermetadata. OtherPCs use
sharedretryfix but must prepare their own reviewed interrupted-state recovery.
Command run_tier1_team_window.ps1 -Worker worker-01 -Original -Hours14
-ReuseVerifiedGates -ReviewedDisconnect;confirmation AUTHORIZE TEAM WINDOW 14.00H.
New claim prevents blind reuse of consumed recovery. No assistantstudylaunch.
Progress174completed,275pending,1infraNA(cp23),not175done. UnfinishedinfraNA not
counted unsolved. Internetoutage cause is userreported;logs establish disconnect.

Shared transport update (2026-11-08): Mistral initial-output wait is now240s; Muse240s and Super180s remain unchanged. Idle60s/absolute900s, retry policy and episode budgets remain unchanged. Adopt between windows with valid source/config/recovery bindings; preserve historical180s receipts and deferred work. Do not update source beneath an active runner or reseal used recovery plans. See docs/research_record/RESEARCH_RECORD.txt for diagnostic evidence and limits.


Hamza-specific12Nov integration:see[review](../../docs/hamza_launch_order_20261112.md). Exact211assignment and saved budgets retained;user-requested ordinary non-Muse first,deferred/Muse last order is sealed locally. Fresh qualification required before the supplied one-shot launcher;no other-host recovery flags reused.
