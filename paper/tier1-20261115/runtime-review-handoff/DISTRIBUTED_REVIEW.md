# Review the 40 new runtime pairs without transferring raw evidence

This is the active handoff for the 40 newly complete pairs in the
worker-01 recovery handoff. Use the complete rows in PAIR_MAP.csv under
docs/team-progress/runtime-trace-recovery/worker-01 on main. The pair map
contains 80 unique arms. The coordinator holds five and worker-01 holds 75.
Each host reviews its episodes locally. The coordinator joins labels using
the full episode IDs after the reviews. No ZIP transfer is required.

## Worker-01

Use your verified local staging ZIP
WORKER01_RUNTIME_REVIEW_75_STAGING_PRIVATE.zip. Review all 75 arms,
including the five worker-01 arms whose mates are on the coordinator.
The other 70 local arms comprise 35 pairs. Fetch main for this protocol
and WORKER01_INSTRUCTIONS.md beside it. The earlier instruction to wait
for the five private extracts is superseded. Keep the five coordinator
episodes out of the local worksheets. They are enumerated in
COORDINATOR_FIVE_INPUTS.json in this directory.

Run two independent review sessions, A and B, on the same 75 episodes.
Neither session should see the other's annotations, pair assignments,
condition labels, automated labels, or the original 24-pair findings.
Give each a separate copy of the blank worksheet and the local evidence.
Treat saved commands as text and never execute them. Use the three
coding rules in WORKER01_INSTRUCTIONS.md, including the hexadecimal
cue rule and the indeterminate category for unresolved timed-out tests.
Review all episodes before comparing the worksheets.

## Coordinator

Run two independent reviews under the same rules on the five extracts
already held locally. Keep the original 24 reviewed pairs separate.
Combine A with A and B with B across hosts by exact episode ID. These are
two independent assessments of each episode with different sessions
handling the two host subsets. Compute agreement before adjudication
and verify that all 80 IDs match the 40 complete pairs.

## Publish only the coding handoff

After both local reviews are complete, publish the following files on main
under docs/team-progress/runtime-trace-recovery/worker-01/behavior-review/:

- review-A.csv and review-B.csv with all 75 IDs, Y/N/U for all three fields,
  and line/turn or oracle ordinal references. For N or U give a short
  generic reason, such as unresolved timeout or no confirmed execution.
  Do not copy commands, prompts, candidate values, or output text.
- READINESS.md with packet filename, SHA-256, row counts, coverage gaps,
  review method, and confirmation the two passes were kept independent.
- SHA256SUMS.txt for the published review CSVs. The packet's checksum is
  recorded in READINESS.md and the packet stays with the host.

Keep raw transcripts, model commands and messages, private candidate
values, original submissions, and evidence ZIPs on their existing hosts.
Keep the original review CSVs separately if a publication field needed
generalization. The coordinator will adjudicate disagreements from the
source references and may ask the host to inspect a specific line.

Fetch latest main before committing. Verify the commit on origin/main.
Return the commit hash and paths so the coordinator can fetch the labels
directly. Do not rerun episodes or change the prior labels.
