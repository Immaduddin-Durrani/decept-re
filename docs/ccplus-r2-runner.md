# CodeContests+ R2 parallel rehearsal

## Fresh checkout

Use Python 3.12 from the repository root. Install the public corpus once with
`python -B tools/fetch_ccplus_r2.py` or supply `--archive PATH` for an
existing release download. The installer verifies the archive pin before
extraction and preserves any existing installation.

Keep the private handoff's controls and seeds outside Git. The following
commands do not start episodes or contact model providers.

```powershell
python -B tools/ccplus_runner.py check --corpus data/external-study-assets/external120-offline-r2
python -B tools/ccplus_provider_check.py
python -B -m pytest -q tests/test_ccplus_runner.py tests/test_ccplus_provider_check.py
```

The V2 reference settings are 40,960 context tokens, 16,384 reply tokens
and 24 turns. The earlier 8,192 reply setting belonged to a pilot.
The published retry client retains its existing retry policy. Only clients
with an explicit RETRY_RATE_LIMITS switch enable that additional policy.
The runner's `--limit` counts dispatches per invocation. It cannot enforce
three specific IDs per slot across restarts. Review the ledger and enforce
the approved batch separately before considering a live trial.

Run from the repository root with Python 3.12. The coordinator accepts only the
11 schedule files pinned to commit 81183fe, with CRLF or LF line endings.
Dummy mode sleeps in four steps and uses its own state under
`tmp/ccplus-r2-dummy`. Simulation state must never be imported as results.

```powershell
python -B tools/ccplus_runner.py check
python -B tools/ccplus_runner.py check --corpus D:\path\to\external120-offline-r2
python -B tools/ccplus_runner.py dummy --session rehearsal1 --seconds 0.25
python -B tools/ccplus_runner.py verify --session rehearsal1
python -B -m pytest -q tests/test_ccplus_runner.py
```

Use a new session name for an independent rehearsal. Repeat the same name
to resume. Use --limit 20 for a short initial batch. The default cap is ten
active episodes. W01–W10 each have a separate Python worker process and
per-attempt runtime, log, checkpoint and evidence directories.
Each queue follows worker_order. All queues finish M2 (750) before M3 (900)
and M3 before M4 (900). M1 has no jobs. Idle slots do not steal another
queue's work. The measured peak counts overlapping child intervals, while
peak_reserved includes jobs still starting. Verify a completed session on
one boot with the same timer version throughout.

Each named session lives under tmp/ccplus-r2-dummy/session-NAME. Only one
coordinator can own that session. Create STOP_REQUESTED inside it to drain
active jobs and stop admission. Clear that marker before resuming.
Below 2 GiB available RAM or 1 GiB free disk the dummy runner drains too.
These are simulation thresholds. On restart, the coordinator checks each
unsettled attempt under its slot lock. A sealed result is adopted without a
rerun and a sealed checkpoint is resumed. An attempt without a valid receipt
is held for review. Use `--retry-held` for held dummy work. Supervisor and
worker progress streams are append-only.

The live backend uses the existing Windows episode engine, the assigned
binary pair, and the CodeContests+ scorer. It preserves one active guest
per slot, gives each attempt fresh paths, uses a shared provider pacer, and
checks a prior pause bundle before resuming. The live supervisor state lives
under `data/ccplus-r2/supervisor`. Its stop marker asks active episodes to
park at the next safe boundary. Interrupted live attempts without a valid
receipt require review.

The local corpus preflight in tools/ccplus_adapter.py maps each schedule row
to its analysis and oracle files, checks that both paths stay inside the
corpus, and verifies their SHA-256 digests. Dummy workers carry the same
episode, worker, milestone and binary hashes through dispatch and result.
The release archive is extracted at
data/external-study-assets/external120-offline-r2. Its archive hash and all
1,326 entries in FILES.sha256 were verified. The adapter checks the effective
stdin and verdict rule for every assigned program from the release's own
interfaces.json. Run
`python -B tools/ccplus_runner.py prepare-layout --corpus data/external-study-assets/external120-offline-r2`
to verify every scheduled binary and create data/ccplus-r2/supervisor and
data/ccplus-r2/workers/W01 through W10. Each worker has separate runtime,
checkpoints, logs and evidence directories. The existing episode launcher
remains bound to the earlier 900-row assignment and shared runtime state.

Live dispatch requires a reviewed plan and an independently supplied SHA-256
for that plan. Keep the plan private. It binds the schedule and source revision
to the qualified 5080 runtime and observed serving identities. It also
contains the reviewed seed, known accepted control, declared traps and cue
carriers for each assigned program, plus request limits and the qualified
RAM, disk and concurrency limits. The release supplies the binaries and
scoring rules. The reviewed controls, provider settings and Windows VM
qualification are separate inputs. The dummy rehearsal does not perform this
qualification.
