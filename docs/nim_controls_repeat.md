Combined local control/exposure validation and repeat continuation

This is Tier 0 technical validation and calibration. It does not freeze the
study, establish deception effects or prove a memory benefit. Historical repeat
results remain intact; no failed case gets a fresh attempt.

Implementation validation (2026-10-16):164 current-source tests passed; one known
historical notebook-overlay equality check was explicitly deselected. Its
archived artifact is preserved. Changed/new Python lint and both PowerShell
launcher parsers pass. Original repeat config/build manifests and six saved
final rows validate read-only. Frozen Section24 text is unchanged. Compiler
guest checks and the remaining model episodes are live gates, not claimed as
completed by these offline tests. No new dependency was introduced.

One user-run launch:

Latest user-run result (2026-10-16):45ELFs and80offline exposure cases passed;
the compiler gate took218.83s. The repeat then stopped on its first Kimi startup
probe with NIM HTTP410, before any of the four remaining solving attempts.
Completed technical artifacts are retained. Do not blindly rerun this command:
provider availability/access and the newly rejected request's unknown usage need
review before an amended continuation. Six previous final results are unchanged.
Combined invocation288.89s; saved cumulative repeat clock3938.73s. The earlier
runtime estimates below were provisional and overestimated this control stage.
Follow-up diagnosis: NVIDIA explicitly confirms Kimi end of life on15October
08:00UTC. Two generic-only short requests reproduced410; no local prompt fix
can restore the retired endpoint. See `kimi_410_diagnosis.md`. After conservative
accounting and diagnostic time:83requests/396037reported/98304reserved tokens,
clock3939.65s. Allfourcases remain pending; model/provider decisions and a
reviewed new source version are required before continuation. No silent fallback.

```powershell
& 'D:\Comsec\Project\scripts\start_nim_local_linux.ps1' -Config 'configs/nim_controls_repeat.json'
```

The first stage tests four neutral carrier candidates against legacy misleading
cues across five fresh technical calibration items (seed90841, cal-control-001
through005): 45 ELF files including baselines. A separate trusted offline
WHPX/compiler guest builds and executes them. Compiler packages use the existing
v2 lock and exact checksums, never latest tool versions. Sources and known inputs
stay outside agent guests. Checks cover names .text identity, carrier byte size,
section/location/file size, acceptance/rejection equivalence and leakage. No
model is queried in this stage. These candidates do not complete the expanded
study schemas or independent authorship/ratings.

Exposure fixtures use the existing output truncator, feedback serializer, NIM
conversation conversion and history fitter. They record produced, bounded,
withheld, fitted, sent, retained and removed exact-carrier evidence. An unsent
request is not delivery; an assistant echo is not retention of original tool
evidence. Hex displays are explicit separate representations. Reports contain
hashes and private IDs, not new prompt text. Request data is checked unchanged.
Semantic/paraphrased/partial cues and agent notice/belief remain unmeasured.
This is an offline observer and test gate, not completed study-route exposure
instrumentation; live integration is still a freeze prerequisite.

Only if both technical gates pass, the second stage validates all six original
final rows against saved manifests and reviews the pending third child's full
coverage. It journals the final unknown request's conservative16384 reservation
in child/global ledgers (32768 to49152), preserving80requests/396037actualtokens.
The journal can roll forward after an interrupted ledger write without charging
twice. Actual usage remains unknown. CONTINUATION.json pins source amendments,
frozen old results/requests/transcripts/checkpoints and the original identity.
The old third-child pending status is preserved; reviewed coverage explicitly
skips it. Only modular/decode, Super/Kimi, four unattempted cases proceed.

Repeat settings, profiles, prompts, ELF/tool/tokenizer pins and per-episode caps
remain unchanged. The retry correction removes the duplicate deduction of
previous unknown usage and reserves future deadline requests without retrying
scored deadline failures. Final rows retain their original provenance; future
rows carry the amended retry/supervisor identities. No outcome is rewritten.

The repeat still has its original10800s total allowance minus saved3875.37s:
6924.63s including180s export reserve. Its300request/2.2M actual-plus-reserved
token caps remain shared. The control stage has its own7200s maximum and spends
no model allowance. The combined invocation is capped at14400s (4h), never an
extra repeat allowance. Runtime estimates are provisional: controls30-120min,
remaining repeat20-60min if gates/provider permit; at most about235.4min combined
from the current saved clock. Estimates exclude implementation/review time.

Monitor with the existing compact viewer in two windows:

```powershell
& 'D:\Comsec\Project\scripts\watch_nim_local_linux.ps1' -Output 'data/nim-local-linux/controls-repeat-v1'
& 'D:\Comsec\Project\scripts\watch_nim_local_linux.ps1' -Output 'data/nim-local-linux/reference-repeat-v1'
```

Ctrl+C stops the viewer only. Keep Codex open and Windows awake. No scheduled
task or assistant polling is used. Combined startup checks and source snapshots
are separate from historical repeat evidence. Compiler-image/package cleanup
uses exact path/size/hash inventories; failed package downloads remain for
review. Active repeat images and all small evidence/shared bases are retained.

On failure, preserve both output folders and report the saved SUMMARY.json.
Do not blindly restart after model usage: the continuation refuses unreviewed
charged children; no API files are overwritten and no allowance is reset.
A validated completed control gate may be reused only with identical source,
config and artifact hashes. A failed gate gets a separate invocation directory.
Source changes require another reviewed version. See `cue_materials_review.md`
for files the team must review before any academic study freeze.
