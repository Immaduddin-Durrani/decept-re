# Reviewed continuation after the pre-episode memory stop

Run `7f8a5ae71a364fcea8d8724b522b1687` stopped before any episode guest started. The recorded first-episode headroom was 5.278 GiB physical RAM against the unchanged 6 GiB requirement; commit headroom was sufficient. Both temporary base compositions completed, but their image files were removed during successful cleanup. No episode result/checkpoint exists and API requests are zero.

Preserve this failed run and its original clock. Its 213.375 seconds remain charged against the original 10800-second integration allowance. The continuation additionally reserves 60 seconds for offline diagnostics/preparation, leaving **10526.625 seconds** (about 175 minutes), including the original 180-second export reserve. No allowance is deleted, reset or duplicated.

The continuation binds the exact failed-run inventory, original allowance hash, unchanged source/runtime/review/binary pins, Git provenance and all 100 unattempted assignments. It can claim the existing allowance only while that predecessor and ledger still match. Any episode evidence, guest-start event, altered file/clock, incomplete cleanup, unexpected surviving image, API spending or changed assignment blocks this specific continuation. Another failed claimed attempt requires a new review; this command cannot be automatically replayed.

Canonical binaries and completed review/validation evidence are reused. Temporary base images have to be recreated because successful cleanup removed them, then checked against the adopted base hashes. That recreates execution inputs; it does not repeat completed specimen validation or any completed episode.

Close memory-heavy applications before launching. The minimum remains **6 GiB available physical RAM and commit headroom** at the required checks. Starting with roughly 7–8 GiB available RAM provides a useful margin for image preparation and other applications; this is a recommendation, not a changed gate. Guest allocation remains fresh isolated 4 GiB analysis plus 1 GiB pristine oracle, with serial episodes and the same isolation/cleanup requirements.

```powershell
& 'D:\Comsec\Project\scripts\resume_and_monitor_adjudicated_integration.ps1'
```

The command launches a hidden supervised continuation and opens the viewer. It uses the prepared `integration-headroom-continuation-v1` plan. Ctrl+C closes only the viewer. Reconnect with `scripts/watch_resolved_cues.ps1 -Output '<printed new output folder>'`.

Estimate remains 30–120 minutes, subject to the remaining original budget. There are 100 scripted technical cases and zero model/API calls. No model eligibility, Tier 1 launch or study freeze is implied. No guest or continuation has been launched by the coordinator during preparation.
