# Worker-01 research status:6November2026

UTC snapshot:2026-11-06T10:06:49Z. Active allocation450episodes.
Execution states:167completed,282pending,1claimed. No other execution states observed
in this owned-ledger snapshot;unfinished work is not classified as unsolved.

Saved-result-backed recorded outcomes:114solved,53unsolved,0invalid/missing
completed records. All167primary-analysis eligibility decisions remain unadjudicated.

| Difficulty | Solved | Unsolved | Completed |
|---|---:|---:|---:|
| Easy |63|3|66|
| Medium |35|25|60|
| Hard |16|25|41|

| Model | Solved | Unsolved | Completed |
|---|---:|---:|---:|
|meta/muse-glimmer-30b|29|27|56|
|mistralai/mistral-large-4-1t-a52b|53|2|55|
|nvidia/nemotron-3.5-super-vl-120b-a12b|32|24|56|

Full compact metadata and breakdowns by condition/program are in
worker-01/20261106T100649Z-research-outcomes.json. Every completed episode has
recorded outcome,termination,turns,tokens,elapsed seconds,oracle labels,resulthash,
source binding hash/kind,unknown-usage reservation when available,and available
recovery/waiver/protocol flags. No answers,trap data,commands or transcripts included.

Recorded solves require correct oracle evidence and frozen external/internal
identity agreement. Recorded failures require false outcome,no infrastructure
error,and a recognized model-failure termination. Final eligibility,duplicate
selection and cross-worker reconciliation remain separate reviews. Older failed
attempts are retained,not added as independent model outcomes. No freshqualification
claim is implied by resumed or waived records. Unknown fields are null.

This is a local execution-ledger snapshot,not projected remote evidence. Other
workers' outcomes must come from their own saved-result exports;unavailable peer
outcomes remain unknown. Live work can advance after this timestamp. No tests,
APIprobes,VMs,episodes,ledger edits or original-evidence modifications performed.

## Finished12hwindow20261106-114241

174completed(116solved,58unsolved);275pending,1paused.15newcompletions in window. Verified clean plannedpause. Muse636a0f259e48b147/eval-emh-15/B-messages-misleading savedturn5;fullstate hashes verified,remaining original budgets retained. Per-ID completed/pending states and solved/unsolved metadata:docs/team-progress/worker-01/20261106T183338Z-research-outcomes.json. Finaleligibility remains unadjudicated. Nextuserlaunch24huses new450share,reuses verified gates,resumes savedstatefirst,skips174done. No tests/probes/VMs/episodes/ledgerchanges.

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
