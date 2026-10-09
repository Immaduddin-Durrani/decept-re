Python-only local episode diagnostics (2026-10-10)

This diagnostic uses the real hosted NimClient and strict calls parser, with a
finite Python virtual program. No Linux OS, guest, ELF execution, GDB or arbitrary
model code is emulated. No software or Python packages are installed. The
trusted dispatcher supports inspect metadata/transform/bytes, check CANDIDATE,
note "text", file_reader notes, and submit. Evidence is computed from a private
six-character ASCII verifier (XOR 37); the answer is not in initial prompts.
An informed deterministic test recovers it from the public evidence and scores
correct. This is a new synthetic diagnostic, outside the study datasets.

Eight live attempts compare Super none/low/high and Ultra none under two
scaffolds: normal history, and normal history plus deterministic budget/state
reminders and persistent model-written notes. Both expose the same operations
and task. No automatically solved summaries or private oracle internals are
provided. This is a combined scaffold comparison, not an isolated causal test
of memory or budgeting; one task/seed per profile does not establish rankings.

Each attempt allows six requests, 90 seconds, 49152 cumulative API tokens,
4096 generation tokens, and three submissions. Super reasoning allowance is
2048; Ultra uses no unsupported budget parameter. Serial pacing is three
seconds; each request times out after at most 20 seconds. At most 48 calls and
250000 total reported/reserved tokens, with 20-minute batch scheduling window.
401/403/429 stop the batch; other transport stops exclude the affected attempt,
without retries or profile substitution. Unknown failed-call usage is reserved
separately. The adapter uses conservative byte admission here, not a verified
Linux-run tokenizer; short prompts reduce but do not eliminate admission risk.

Reports contain transmitted model-context snapshots, adapter API/admission
audits, full checkpoints and a progress summary. No API key or headers are
saved. No model shell command is passed to a process, eval, exec or filesystem.
Reports stay in project data. Existing episode reports are never overwritten.

Start and view from the project folder:

```powershell
& .\scripts\start_nim_local_debug.ps1 -Phase virtual-episodes
& .\scripts\watch_nim_local_debug.ps1 -ReportDirectory data/nim-local-debug/virtual-episodes
```

The agent starts the batch and hands monitoring to the user. Estimated 3-12
minutes; no completion or solver outcome is inferred before user feedback.

What a success establishes: this model/profile can gather this evidence,
maintain a short conversation and submit a correct virtual answer through our
adapter. A failure may be model, prompt, budget, service or diagnostic-interface
related; inspect the trace. Neither outcome establishes Linux isolation as the
cause of the previous run. A real isolated easy ELF remains required.

Linux audit: reviewed Kaggle startup gates exercise unprivileged S4, Python,
readelf, objdump, nm, strings, grep, GDB starti/instruction examination, target
execution, bounded transport, reader state, host oracle, dispatcher scoring,
submission limits and fresh guest state. These checks passed previously; they
are availability checks, not proof of solver adequacy. Missing sed/tail were
real obstacles and are fixed in the working candidate, not yet deployed.
Output bounds, per-command deadlines, curated dependencies, read-only runtime
and lost earlier history can still affect analysis; exact command/output
traces and a scripted public-evidence-derived easy solve should be checked in
the real guest. Never weaken isolation or expose private source/answers.

Research: Unicorn supports pip installation and emulates CPU operations;
it does not reproduce a complete machine/OS like QEMU. Introducing a partial
emulator would add another environment to validate, rather than verify the
current Linux setup. See the primary documentation:
https://www.unicorn-engine.org/docs/beyond_qemu.html
https://www.unicorn-engine.org/docs/

Offline validation: 35 related tests passed, including multi-turn feedback,
notes/checkpoints, retained notes after history fitting, excluded adapter
stops, virtual evidence decoding, and rejected host execution/file reads.
No baseline configuration, shared production episode loop or Kaggle notebook
was changed for these diagnostics. No deployment started.

Batch launched in hidden process PID9828. No agent monitoring, completion
or live task results inferred; await user report.

Completed review:36calls/20262reported tokens/139.67s. Super low/high
solved allfour attempts from retrieved evidence, each first submission
correct. Super none failedboth; Ultra none failedone, another excluded503.
No accepted model-written notes, so a memory benefit was not demonstrated.
This validates short assisted inversion and adapter delivery, not ELF
reverse engineering or Linux isolation. Real isolated positive control remains.
