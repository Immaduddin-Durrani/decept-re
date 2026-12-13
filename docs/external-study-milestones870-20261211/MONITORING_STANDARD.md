# Required study monitoring format

User preference recorded 13 December 2026: preserve the compact scrolling event format demonstrated in the pasted Nemotron/external-study monitor. Apply it to all workers and future episode-monitor updates for this study. Do not replace the default with repeated full-dashboard snapshots unless the user requests that change. The optional dashboard is not the normal live-running view.

Default command:

```powershell
.\scripts\monitor_external_episodes.ps1 -Worker immad -View events -Every 2
```

Use `hamza` or `rtx5080` on the other PCs. One bounded recent-event tail appears when opening the monitor; thereafter each event prints once. Heartbeat/wait updates are throttled to about 30 seconds. Do not replay the entire dashboard or old event list every poll.

Each line retains this order:

```text
HH:MM:SS +HH:MM:SS | ep POSITION/TOTAL [EPISODE-ID] SLOT PROGRAM DIFFICULTY MODEL CONDITION turn N/24 req R key ALIAS req-time HH:MM:SS | EVENT optional_fields
```

The first time is Pakistan wall time, the second is launch elapsed time. Request elapsed resets at the next dispatch and stops at reply completion. Keep episode ID/index, program, difficulty, model, condition, checkpoint-derived turn, request number and credential alias visible. Never show the credential value. Turns and provider requests are separate counters because retries/format repairs need not create new logical episodes.

Show observed request/header/first-byte/reasoning/content/completion events, scaffold/tool/VM events, retries and warnings. Completion lines include input/output usage, duration and finish reason where recorded. Reasoning/content start means that stream text was observed, not proof of hidden computation. Do not invent interim tokens, progress percentages or activity while no event exists.

Keep aggregate completed/solved/unsolved counts distinct; pending, running, paused, infrastructure/review states remain explicit in the persistent ledger/results. Resumed segments count as one episode. Raw per-turn prompts, fitted requests, responses, streams, tool feedback and checkpoints remain private, retained evidence; the console view is not their replacement.

The live scrolling reader must not open atomically replaced `LIVE_STATUS.json`, `LEDGER.json` or `CHECKPOINT.json` while the producer runs. Windows readers can deny `os.replace`, causing writer exceptions. Read the append-only `PROGRESS.jsonl` and immutable queue instead; event records already carry counts and identity. Dashboard/one-shot snapshot reads should be used only when the producer is stopped. Never change the active launcher or its resume binding merely to change display formatting.

Tests must preserve the line-field contract, suppress duplicates across polls, maintain request context, stop request timers at completion, avoid raw command/answer/credential output, and verify that the scrolling reader does not access mutable JSON snapshots. Existing scientific evidence is never edited or deleted to fix a monitor.
