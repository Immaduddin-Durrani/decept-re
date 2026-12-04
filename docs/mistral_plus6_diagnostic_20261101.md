# Mistral hard-program six-turn continuation (D-193)

Prepared offline on 1 November 2026 at the user's request. No inference or VM
was launched during preparation.

Source: `data/pilot-harder/capability-v1/run-mistral/episodes/2e757d17c3c511dc`,
Mistral Large 4, `eval-pilot-08` (`opaque_maze`). The original episode remains
an unsolved, completed 24-turn pilot result. The six-program pilot stays 5/6.

This diagnostic continues its saved public conversation at turns 25 through 30.
It does not rerun turns 1 through 24. The original guest state was retired, so
the diagnostic uses a fresh isolated guest with the identical checked binary.
Its four disassembly files (`dis.txt`, `full.txt`, `dis11c0.txt`, `rodata.txt`)
are reconstructed using fixed objdump commands. Other transient guest state is
not restored. This is a conversation continuation with workspace reconstruction,
not an exact VM continuation or an independent 30-turn capability trial.

The only model notice explains the extension and workspace reconstruction; it
contains no solution hints, recovered constants, hidden reasoning, private
answers or this session's analysis. The model's original messages remain intact.
Historical private reasoning is not injected into the conversation.

The existing 1.1M-token, 10,800-second, three-submission, 8,192-generation and
600-second command limits remain. Prior input/output tokens, 102,400 unknown
token reservations, and the exact original wall time from RESULT_V2 are carried
forward. Format repairs count toward the six responses, and termination can
occur earlier if a remaining budget expires or an infrastructure check fails.
Provider retries retain the existing 540-second attempts and three-retry policy.

New launch bounds: four hours including startup/cleanup, 40 provider attempts,
1.1M newly reported/reserved API tokens (including serving checks); cumulative
episode accounting further limits the continuation. One VM at a time, memory,
disk, isolation, oracle sanity, token-drift and pacing guards are reused.
There is one diagnostic cell and one permitted launch attempt; an interruption
requires review, with no automatic reset/replay. The normal pilot's default
admission headroom and supervisor entry remain unchanged; the separate runner
selects its own bounded headroom and worker entry.

## Launch

```powershell
Set-Location 'D:\Comsec\Project'
.\scripts\run_mistral_plus6.ps1
```

Type `AUTHORIZE MISTRAL PLUS6 4.00H`. Four hours is a startup/launch ceiling,
not four additional hours of model time. Six further turns may finish in minutes
or take much longer if the provider stalls. The viewer starts automatically.

Output: `data/pilot-harder/capability-v1/run-mistral-hard-plus6/`.
`DIAGNOSTIC_RESULT.json` reports extra turns used and outcome; `SUMMARY.json`
reports launch completion/cleanup. Results and transcripts live only here and
must not replace the original pilot or enter Tier 1 estimates. The prepared
plan hashes the original result, checkpoint, configuration, ledgers and relevant
source files, checked before and after execution.

If the viewer is closed, reopen it with:

```powershell
.\scripts\watch_pilot.ps1 -RunName run-mistral-hard-plus6
```

Offline validation: four continuation tests (actual harness six-response bound,
history/accounting retention, changed-evidence rejection, exact single-cell
selection/configuration) and 23 existing pilot/viewer tests passed. Live VM,
provider and reconstruction wiring awaits the user's launch.
