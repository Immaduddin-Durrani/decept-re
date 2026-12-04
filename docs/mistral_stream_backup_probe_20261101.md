# Exact-request streaming and backup-key test (D-194)

Prepared offline, not launched. This is the transport-validation step before
adopting a changed provider policy in an episode runner.

The first six-turn continuation (D-193) ended with infrastructure NA. It
completed turn 25, then timed out four times waiting for turn 26. Source result:
`run-mistral-hard-plus6/episodes/3cf42352fed2d5fa/RESULT_V2.json` under
`data/pilot-harder/capability-v1`. Its original 24-turn failure and six-program
pilot score of 5/6 remain unchanged.

This probe sends the exact saved request from
`api/002-3cf42352fed2d5fa-request.json`. Only `stream=true` and
`stream_options.include_usage=true` differ. Prompt, history, schema, model,
temperature/top-p and 8,192-generation cap are retained. The reply is saved and
strictly parsed, but never executed. No VM is launched.

## Policy being tested

- Primary credential first; one sequential backup attempt only after a timeout.
- No credential change on 401/403/429, invalid output, incomplete SSE, or other
  non-timeout errors. No model substitution or concurrent requests.
- 180 seconds from request start to first meaningful reasoning/content chunk;
  60 seconds without subsequent meaningful progress; 540-second attempt deadline.
- Empty chunks, role-only messages and SSE keepalives do not reset progress.
  Reasoning counts as progress, but is never parsed as an executable command.
- Preserve partial streams as evidence; require terminal SSE, finish status,
  provider usage, expected identity, token/context limits and strict final JSON.
- After a primary timeout, close its response, wait 15 seconds, then use the
  backup with the identical serialized payload. Both credentials are redacted
  in saved evidence; only labels primary/backup appear in progress output.
- Reuse the project exclusive launch lock and shared pacing file. Reject active
  guests and unsettled pacing. Allow one test launch; no automatic replay.
- Two attempts maximum; reserve at most 34,426 reported/unknown tokens for this
  prepared source request. An unknown attempt keeps its entire reservation.
  Completed usage includes reasoning once, as a subset of completion tokens.

The plan hashes the source request, transport, probe and launcher. Preparation
and `--check` load no credentials and make no API calls. A primary success ends
the test without using the backup; in that case live failover is not demonstrated.
Changing keys is not assumed to change the underlying provider infrastructure.

## User command

```powershell
Set-Location 'D:\Comsec\Project'
.\scripts\test_mistral_stream_backup.ps1
```

Type `AUTHORIZE MISTRAL STREAM TEST`. Expected duration ranges from seconds to
roughly 19 minutes when both attempts reach their full timeout. Progress prints
every 15 seconds, plus first reasoning/content timing and credential-switch events.
Output is `data/pilot-harder/capability-v1/mistral-stream-backup-probe-v1/`:
`SUMMARY.json`, `API_LEDGER.json`, and per-attempt SSE/response/error evidence.

Offline tests: 12 checks passed for payload preservation, meaningful-progress
timeouts, absolute body deadline, partial/missing-usage rejection, single backup
switch, no third attempt, no switch for non-timeout errors, and two-key redaction.
PowerShell launcher parsed successfully. Model/schema streaming support and actual
recovery remain unverified until this user-run test. The ordinary pilot and frozen
Tier 1 clients are unchanged; adopting this policy needs a recorded new version.
