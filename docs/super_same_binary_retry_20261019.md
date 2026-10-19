# Super HIGH amended retry

Version: `super-same-binary-retry-v1`, 2026-10-19. Prepared before any new model request; user launches locally.

The user changed the request from a fresh replacement to a retry of the original program. The unused `super-clean-replacement-v1` plan remains sealed and unlaunched; its seed 928531 must not be run by this command.

Run exactly one amended retry of `high-clean-v1-001`, seed 928511, template `rolling_checksum`. Reuse the exact canonical ELF with SHA256 `1edbea650fa2073d1e0a42e62c2baab8d34e60da8ae1793956b4fad25683eb38`. Start a fresh model conversation and fresh isolated analysis/oracle guests. Reuse the verified binary build and same-profile serving checks; repeat runtime ELF identity, isolation and private oracle controls. No compiler VM, new binary generation, replay of saved model steps, or GLM episode.

Keep Super HIGH's current prompt, model identity, serving profile, tools, and limits: 24 turns; 1800 episode seconds including API waits, tools and retries; 250000 cumulative tokens including unknown reservations; 20480 context; 8192 generation tokens including reasoning; three submissions; two JSON repairs. Existing bounded transport retry policy remains unchanged. Below 6 GiB is advisory; the emergency 256 MiB/5-second stop remains.

All twelve historical records, including the original 200K infrastructure NA, are retained unchanged and linked to the new result. The amended result is selected in a separate, explicit five-program screening view, whether it succeeds or fails. Never overwrite the original result, count the retry as a sixth independent program, convert the old NA into an ordinary failure, or automatically repeat another infrastructure NA. This is an amendment after prior results were observed and must be disclosed in the paper.

Original campaign ceilings remain 28800 seconds, 1440 requests, and 3000000 reported-plus-reserved tokens. Carry forward 6427.765 seconds, 138 requests, 758405 reported tokens and 20480 unknown-usage reserved tokens. Add a conservative 1800-second implementation/preparation/review reserve, leaving approximately 20572.235 seconds, 1302 requests and 2221115 tokens. The new episode is bounded by 250000 tokens and at most 120 transport attempts (24 turns times five attempts); it does not gain permission to use the whole remaining campaign on additional episodes. No refund or allowance reset. The launcher asks for current provider request/token quota and final authorization before claiming the unchanged campaign allowance.

If the retry succeeds, the amended screen has five Super solves across five distinct programs, with the original NA separately reported. The existing 5/5 ceiling-review rule remains. A valid failure yields four solves in the same designated five-program view. Another infrastructure stop leaves that assessment incomplete. No statistical method, final roster, Tier 1 readiness, freeze or academic launch is approved by this retry.

Launch and monitor:

```powershell
& 'D:\Comsec\Project\scripts\deploy_and_monitor_super_retry.ps1'
```

The script displays the new output directory under `data/tier0-high-qualification/runs`. Expected duration: up to 30 minutes for the model episode, roughly 5–15 minutes extra for image preparation, VM startup and export; this is an estimate. The cumulative campaign time ceiling remains in force. Ctrl+C closes the viewer only. `SUMMARY.json`, `SUPERVISOR_CLOCK.json`, `API_LEDGER.json` and `ELIGIBILITY_REPORT.json` retain the result and accounting. Any further failure requires review; rerunning the command after a claimed/completed attempt is rejected because the allowance hash changed.
