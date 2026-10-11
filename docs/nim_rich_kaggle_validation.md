# Kaggle richer validation V2: verified TCG fixes

The user-observed diagnostic passed Linux isolation and Ghidra readOnly import
with exit0 and complete C output for nine functions. Boot/isolation318.5s;
Ghidra503.8s. Original save-mode crash is avoided by readOnly in this test;
its underlying Java cause remains unknown. No Kaggle model outcomes yet.

V2 preserves exact three ELF hashes, four model profiles, tool versions,
SYSTEM_V2 workflow/flat JSON, private oracle and24turns/200k cumulative tokens/
16384context/4096generation. It changes timing and project-save mode; do not
pool these outcomes with local11/12 or claim exact timing reproduction.

Uniform V2 limits:2400active seconds/episode,900seconds/command in host AND
sealed guest,600sboot,3600CPU seconds/QEMU,10GiBhost virtual address space,
4GiBagent and1GiBoracle RAM,2GiBcommand address space.10hbatch/4hchild cap.
These scheduling caps may leave pending cells. Estimate3-8h, uncertain.
Tool validation runs full Ghidra twice, S4 and all declared tools BEFORE
NVIDIA calls. User enables NVIDIA_KEY/APPROVE_RUNTrue; no automatic inference.

Existing uploaded dataset remains immutable; no reupload required. Working
images change only root guest command profile and Ghidra readOnly wrapper.
Runtime manifest hashes are updated consistently; original/derived image hashes
and differences saved. No guest NIC/host shares/secrets/private oracle added.
Mount lookup supports nested /kaggle/input/datasets/zalzalakhan/<slug> and flat
legacy paths. Never writes to read-only input. New V2 output isolates old reports.

Progress: VM lifecycle/phase/CPU/RAM every30s, each tool start/finish/duration,
compact response/evidence previews per model turn; full traces saved separately.
Global request/token allowance shared across binaries, including retries and
unknown-use reserves. Provider/guard stops remain excluded from model failures.

Notebook: https://www.kaggle.com/code/zalzalakhan/decept-re-nim-richer-offline-kaggle-validation
Outputs: /kaggle/working/nim-rich-validation-results.zip
Runtime: /kaggle/working/rich-validation-repo/data/nim-kaggle-rich-validation-v2

Source push precedes guarded redeploy. User monitors; no agent polling of long
runs. Existingdataset readiness/privacy/inventory checked once before push.
Do not retain manual diagnostic monkey patches in the newly deployed notebook.

The following V1 notes are historical, superseded by V2 timing/mount fixes:

# V1 historical publication and setup

The local revised scaffold produced11/12 correct submissions on three seeded
variants of the same easy ELF family. Super low2/3; Super high, Ultra medium and
Ultra high3/3 each. Super low recovered and executed the correct candidate on
turn24 but had no submission turn left; preserve this valid unsuccessful result.
Eight429 requests recovered with bounded retries. These are calibration results,
not broad task reliability, an isolated prompt/tool causal effect or deception.

Kaggle validates exactly these three hashes and four profiles. The images,
Ghidra/radare2/angr/tool manifest, neutral v2 prompt, flat JSON transport choices,
private execution oracle and budgets match local.24turns/600active seconds/200k
cumulative/16384context/4096generation. Super2048reasoning subset; Ultra subset
omitted as unsupported. Agent4GiB/oracle1GiB, commands240s/2GiB, serial execution.
Host inference request180s, transient429/5xx max3 retries/120s total backoff,
one timeout retry. Unknown usage reserves remain separate from reported tokens.

Windows WHPX is unavailable on Kaggle. POSIX resource limits/socket transport
and Kaggle KVMifaccessible otherwise explicitly recordedTCG are host changes;
exact timing reproduction is not claimed. Gate real offline isolation, Ghidra
full decompilation twice, analysis libraries, tracing, read-onlytask and queue
before any model calls. Perbinary public solve/privateoracle/adapter gates still
apply. Failure preserves diagnostics; no hidden deadline/isolation weakening.

Private assets total1,163,536,969bytes, staged with hardlinks and immutable hashes.
Opaque.bin names avoid Kaggle automatically expanding uploaded archives. Source
and bootstrap hashes embedded in a<1MB notebook, no credentials/privateanswers.
NVIDIA_KEY stays in Kaggle Secrets, never mounted into the guest. InternetON
supports trustedhost API only; guest has noNIC/nohostshares.

Publish source/main first. Build notebook:

```powershell
& .venv/Scripts/python.exe scripts/build_nim_rich_notebook.py
& scripts/start_nim_rich_publication.ps1
Get-Content "D:\Comsec\Project\data\nim-rich-kaggle-publication\PUBLICATION.log" -Tail 15 -Wait
```

The publisher checks the existingdataset first to avoid duplicate uploads,
uploads privately, then performs ONE readiness/privacy/inventory verification.
Ifready it deploys the private CPU notebook with APPROVE_RUNFalse. Ifprocessing,
it records pending; user reportscompletion and the samepublisher can be rerun.
No readiness polling/agentmonitoring or automaticinference. DEPLOYMENT.json
confirms actualnotebook acceptance; desired URL alone doesnot.

Desired notebook:
https://www.kaggle.com/code/zalzalakhan/decept-re-nim-rich-kaggle-validation

User enablesNVIDIA_KEY and APPROVE_RUNTrue. REQUESTS_AVAILABLE330 is the run
cap, notRPM/notclaimedaccountbalance.12episodes,2.55Mreported+reservedtokens,
four-hour scheduling ceiling including setup. Estimate90-180minutes IFtools
pass; softwareemulationmaystop ontool/timegates. Eachbinary<=onehour. Upload
ETAdependsconnection; allowroughly5-30minutes plusKaggleprocessing (estimate).

Download nim-rich-validation-results.zip fromoutputs aftercompletion/failure.
Reports include exactrequests/history/token/retryevidence, exclusions, step
traces, tool/S4/platformdiagnostics and oracleacceptedresults; images/source
excluded fromsmallreportZIP. Same-filesystem identicalresume skipscompletedrows,
interruptedguestfreshrestart withspentledgers. Newsessionrecoveryneeds explicit
review, notclaimautomaticcontinuation. No extra modelroster/studyfreeze yet.


Publication correction (2026-10-11): Kaggle returned403 when checking the absent
new dataset, so the original upload neverstarted. Publisher now enumerates the
account's private inventory before creation. Existingprivate403stillstops;
creationreceipt preventsduplicateupload afteranuncertainresult. No inference
or assetchanges. Run foreground tosee uploadprogress directly:

```powershell
Set-Location -LiteralPath "D:\Comsec\Project"
& ".\.venv\Scripts\python.exe" -u ".\scripts\publish_nim_rich_assets.py" | Tee-Object -FilePath ".\data\nim-rich-kaggle-publication\PUBLICATION.log"
```

Keep this terminal open for the upload. Ifdatasetprocessing isreported, no
notebookwasdeployed; reportstatus before repeating. Successfuldeploymentprints
itsURL andrecordsDEPLOYMENT.json; notebookinference remainsdisabled.

A second pre-upload failure was the55-character title, aboveKaggle's50-character
limit. Publisher title isnow45characters and metadata isvalidatedbefore any
receipt/networkoperation. The knownfailedpre-upload receiptwaspreserved as
DATASET_CREATION.title-failure.json so thesameforegroundcommand can runagain.
No fileswere uploadedby eitherfailure; no model/notebooksettings changed.

PowerShell progressfix: parentcp1252 couldnotrelay childUTF8 blockbars.
ASCII-safe progressnowretainspercent/rate, preservescredentialredaction;
finallycleanup preventsorphanuploader trees. Failedchildrenstopped, no dataset
published, failedreceiptpreserved .encoding-failure.json. Same manualcommand.
