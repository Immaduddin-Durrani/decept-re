# Remote T4 message test — 2026-10-13

## Single-command automation (live passed)

Run from any PowerShell folder:

```powershell
& 'D:\Comsec\Project\scripts\start_kaggle_remote_model_test.ps1'
```

Enter current remaining GPU hours when prompted (minimum 2.5). This user-started
command verifies the project account, builds a separate enabled run copy,
uploads it privately and starts the batch with T4x2, internet and a 5400s cap.
The earlier user waiver of quota reset/team checks is retained for this session;
another operator must follow architecture 6.14 and must not inherit that waiver.
Only the explicitly authorized temporary REMOTE_LLM_TOKEN is packed, never the
full .env. No browser code/settings edits or URL pasting are required.
The generated remote notebook contains that one-key private deployment payload
and is Git-ignored. Commit its builder/runtime/config instead; the launcher
recreates it locally on each launch. Never force-add this notebook to Git.

The installed official Kaggle 2.2.4 live SSE log reader is used; completed-output
retrieval alone cannot supply READY while the model is serving. A unique run
marker rejects old-session URLs. Windows logs notebook deployment/download/
load/readiness, the model name and sent/received message, authenticated shutdown,
batch completion, and results download. Reports live under
`data/remote-t4-automation/<run-id>/`, with client records in `client/`, notebook
reports in `kaggle/`, PROGRESS.jsonl, KAGGLE_LOG.txt and RESULT.json. Success
requires both the client result and the downloaded checksum-verified summary
confirming authenticated shutdown. This remains a one-message test with no VM.

Do not run two launches against this notebook concurrently. Active/unknown
notebook status blocks upload. Upload is never automatically retried: a lost
response might already have started a GPU job. Check the notebook link and
ERROR details before relaunching. Closing PowerShell can prevent immediate
shutdown/results retrieval; notebook idle/hard caps still stop its processes.
The automated route passed live in run55ed3f0e5d4a4983918b2575f90385e9;
only small reports were downloaded onto Windows (158545 bytes for the run folder).
Manual fallback below remains available; its split-host message exchange has
already succeeded (architecture F-129).

Notebook: https://www.kaggle.com/code/zalzalakhan/decept-re-remote-t4-message-test

Private publication has `APPROVE_RUN=False` and no GPU enabled. It does not
start inference. This first test sends one message and confirms one reply;
it deliberately boots no local VM and runs no ELF/tool task. The future full
hybrid setup still uses local Windows/WHPX guests and remote Kaggle inference.

1. Temporary user-selected token is configured in the project's `.env` as
   `REMOTE_LLM_TOKEN`. Windows reads it directly. The private notebook contains
   a separate one-key environment file with only that authorized demo value;
   no other `.env` credentials are uploaded. No Kaggle Secret/copy-token step.

2. Select **GPU T4x2**, Internet ON. Set fresh `QUOTA_HOURS_REMAINING` (at least
   2.5h for a 1.5h hard cap plus 1h safety). Record reset/team checks or explicitly
   set `RESET_TEAM_CHECKS_WAIVED=True`. Set `APPROVE_RUN=True`, then
   **Save Version > Save & Run All** (batch). This lets completion end the
   runtime; an interactive editor session can remain allocated after its cell
   finishes and would need manual Stop Session.
   These fields implement the project launch rule; the old quota answer isn't
   silently reused. No new dataset upload or local package installation needed.

3. Wait for **READY** with a `https://...trycloudflare.com` URL. Run:

   ```powershell
   & 'D:\Comsec\Project\scripts\test_kaggle_remote_model.ps1'
   ```

   Paste the URL when prompted. Or supply `-Url 'https://...trycloudflare.com'`.
   The script verifies authenticated readiness, sends a fixed short greeting,
   displays the model reply/token usage and asks the notebook to shut down.
   The final local RESULT.json is under
   `data/remote-t4-client/results/<timestamp>/RESULT.json`.

Expected notebook logs:

```text
GPU_VERIFIED → DOWNLOAD_PROGRESS → MODEL_LOADING → MODEL_LOADED
→ TUNNEL_CONNECTING → READY → MESSAGE_RECEIVED → MODEL_REPLY_RECEIVED
→ SHUTDOWN_REQUEST_RECEIVED → STOPPING → RESULTS_SAVED → NOTEBOOK_FINISHED
```

Expected Windows logs:

```text
CHECKING_READY → REMOTE_READY → MESSAGE_SENT → MODEL_REPLY
→ COMMUNICATION_PASS → SHUTDOWN_SENT → SHUTDOWN_ACCEPTED → RESULTS_SAVED
```

`COMMUNICATION_PASS` means a nonempty correctly correlated model reply, not a
capability/solve pass. The expected marker is reported separately. Shutdown
acceptance confirms control-message receipt; notebook `NOTEBOOK_FINISHED`
confirms cleanup of the owned model/tunnel processes. Check Kaggle session
status if you need to verify GPU allocation was released.

Pinned Granite4.2 8B Q8_0 uses existing b11557 CUDA backend and nonthinking
template controls. Context2048/max output64/temp0 are narrow connectivity-test
settings, not the original rich-task profile. Model weights are split1,1 and
full GPU offload plus allocations on both T4s gate READY. Cloudflared2026.10.0
Linux binary is checksum-pinned. No Ollama, QEMU, JDK or tools run on Kaggle.

The public tunnel exposes only authenticated `/ready`, `/chat` and `/shutdown`.
One model call maximum, bounded body/reply, no streaming/tool routes/model-pull
routes. Repeating the same request ID returns its saved result without another
model call. New requests after the first are refused. Gateway-to-model timeout75s,
Windows HTTP timeout90s; no automatic message retry. This deliberately avoids
the known125s Cloudflare edge limit for the short test; actual connectivity is
not guaranteed by offline tests or publication.

Notebook hard cap90min includes download/load/serving. It stops after15min
without authenticated client activity, when the client requests shutdown, or
when either server exits. Estimate15–40min setup, then seconds–2min for testing;
download speed varies. Existing GPU campaign minimum2575.16s plus this cap stays
below18000s. Do not use the previous quota answer as fresh availability.

Reports are checkpointed to `/kaggle/working/remote-t4-test-results.zip` and
`.zip.sha256`, excluding secrets/weights/backend binaries. Raw model request/
response and failures are saved separately from compact console logs.
Model/backend/tunnel downloads remain on Kaggle. Never bulk-download those
outputs onto Windows: retrieve only small result archives, checksums and logs.
Preserve pinned recreation configs locally. No Kaggle artifact deletion was
performed; user clarified that the concern is local project/repository growth.
No long-run monitoring by assistants; user monitors Kaggle and reports outcomes.

Kaggle's arbitrary tunneled-serving support remains unverified, as recorded
in the feasibility research. Failures save evidence and stop owned processes;
there is no automatic provider substitution or policy/limit bypass.
