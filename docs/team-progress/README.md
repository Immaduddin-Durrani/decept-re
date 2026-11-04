# Team progress snapshots

Ownership is fixed in the original worker assignments and MILESTONES.json:Immad540,
Hamza360,disjoint whole programs. Progress comes from each PC's local ledger; Git is
an exchange of dated snapshots, never a live lock or source of executable claims.
Do not change runtime ledgers or assignments from these reports.

After each finished, paused or interrupted window, the local agent should export:

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
python -B .\scripts\tier1_team_progress.py --assignment '<existing worker assignment>' --ledger '<local CAMPAIGN_LEDGER.json>' --output ".\docs\team-progress\worker-02\$stamp.json"
```

Use worker-01 for Immad. Use each PC's configured Python interpreter. The export
contains episode IDs/statuses,assignment identity,counts,ledger hash and timestamp;
no API keys,prompts,answers or VM images. Completed,paused,claimed,infra_na,
interrupted_unknown and pending remain distinct; a claimed cell is not proof of a
recoverable checkpoint. Missing local ledger membership is marked unknown.

Pull between windows after preserving local changes. Select the latest dated export
for each worker and generate the combined shared file:

```powershell
python -B .\scripts\tier1_team_progress.py --merge '<latest worker-01 export>' '<latest worker-02 export>' --output .\docs\team-progress\SUMMARY.json --replace-summary
```

The merge rejects overlapping episode ownership and mismatched configs/duplicate
workers. SUMMARY.json remains a dated snapshot; stale or absent teammate evidence
must never be reported as current. Both workers' statuses must be available before
claiming a combined450/600/750/900 milestone. Stage only progress snapshots and their
summary to main; never include .env,raw evidence,large assets or local ledger files.
Review and preserve interrupted episodes; publishing progress does not authorize
replaying them or bypassing qualification. Never pull code into an active window.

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
