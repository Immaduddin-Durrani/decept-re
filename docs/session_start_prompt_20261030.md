# Prompt for the next project session

Copy the text below into a new session opened at `D:\Comsec\Project`.

```text
Continue this project from its saved state. Work only in the main session and
inside D:\Comsec\Project. Do not launch Tier 1, calibration, VMs, provider/API
probes or other workloads. Do not delete evidence, change frozen settings, use
credentials, or push anything merely because you are reading this handoff.
Skills and agent delegation require my explicit named request for this task.

First read the applicable AGENTS.md instructions. Then read
D:\Comsec\Project\PROMPTS (DON'T DELETE)\architecture.txt COMPLETELY, first line
to last line, including the final mandatory prompt. Use sequential numbered
chunks that fit the output limit. Check that no output was truncated and that
there are no gaps or overlaps in the completed line ranges; reread any truncated
range in smaller chunks. Keep a reading ledger with the path, total lines/pages,
exact completed ranges and next range, and preserve it across context compaction.
Search, headings, summaries, file-open success and automated line counts do not
count as reading. If you cannot finish, say exactly what remains unread; do not
claim complete understanding or start implementation.

Then read in full, with the same chunk discipline, every file in the reading list
in architecture.txt section 0.106 (including this prompt and
docs/architecture_reorganization_20261030.md), and read both root PDFs page by
page, checking tables, formulas and the listing against the extracted text. Do
not silently skip a missing or unreadable file. Large raw evidence and hash
manifests are machine-verification inputs, not substitutes; reading them is not
authorization to run a lengthy verifier. Never open or print .env values or
private answers.

Do NOT read docs/research_record/RESEARCH_RECORD.txt end to end. Look up decisions
(D-###), findings (F-###) and ideas (I-###) there by ID or search when
architecture.txt or the index points to them. docs/archive/ is integrity-only.

Resolve old notes against later explicit decisions: the historical pilot is
finished; calibrated-v3 Tier 1 is frozen but UNLAUNCHED; no Nemotron 3/3.5
performance equivalence is assumed; the count is 56/60 ever solved across original
and selected diagnostic stages, not 59/60 or one uniform rate. Do not revive
obsolete pilot resume commands or retired VM snapshots.

After reading, check the referenced small receipts and repository status without
launching anything. Follow maintenance rule 0.C in architecture.txt: update 0.B,
0.107 and the record only if state changed, and add a temporary handoff only if I
ask. If a temporary handoff block exists, migrate its durable facts, then delete
only that block, preserving the final mandatory prompt verbatim. Finish by
reporting full-reading coverage, verified current state, remaining Tier 1
preparation and any resource decision needed. Wait for my next instruction before
implementing or launching new work. For anything taking several minutes, prepare a
PowerShell command with progress for me to run/monitor; do not start it or wait on
it yourself unless I explicitly ask.
```
