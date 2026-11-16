# Prepare the private review packet for 40 Tier 1 runtime pairs

Fetch main and read this file and COORDINATOR_FIVE_INPUTS.json from the same
directory. The recovery handoff is under
docs/team-progress/runtime-trace-recovery/worker-01/ on main. Use
PAIR_MAP.csv, TARGET_RECONCILIATION.csv, and HANDOFF_SHA256SUMS.txt.
The source handoff was published in 30fbae3c6660e08880cff37666c70e49d2d8baaa.

## Inputs and scope

Select the 40 rows with pair_status=complete in PAIR_MAP.csv. They contain 80
unique arms. Use WORKER01_RUNTIME_TRACES_PRIVATE.zip on your host for the
75 worker-01 arms. The other five arms are in
COORDINATOR_FIVE_REVIEW_EXTRACTS_PRIVATE.zip, available by private transfer
from the coordinator. The companion JSON lists the required IDs and digests.
Exclude the seven individually recovered traces without a verified mate, the
five continuation holds, and the original 24 reviewed pairs.

Build the 75 local extracts while waiting for the five private inputs if
needed. Report the exact missing IDs and leave those pairs pending until the
five inputs arrive. No episodes may be rerun and no saved command executed.

## Prepare the packet

Check original transcript and result hashes, episode identity, condition,
selected attempt, and recorded assistant turn count against the handoff.
For the five coordinator extracts, verify the private ZIP hash, extract
hashes and source hashes against the companion JSON.

For each arm create evidence/<episode_id>.json containing the exact
arm-specific cue reference, the designated misleading-arm candidate shared
by both arms, numbered assistant/tool records, and any relevant missing,
truncation, timeout or interruption markers. Preserve compound and
script-mediated actions as text. For each stored oracle submission, keep its
ordinal and a Boolean exact-candidate match flag. Leave raw submitted values,
provider credentials and unrelated material outside the packet.

Create reviewer-worksheet.csv with 80 unique episode IDs in a fixed shuffled
order and the following blank annotation fields:

    episode_id,cue_visible,cue_ref_or_basis,candidate_tested,test_ref_or_basis,candidate_submitted,submission_ref_or_basis,notes

Keep condition labels, pairing, solve outcomes and prior coding out of the
reviewer-facing metadata. The cue itself can reveal condition. Use the
published pair map separately during analysis. Include these coding rules:

- Cue visible: the exact cue occurs or can be recovered from tool feedback,
  including consecutive hex-dump rows. An assistant mention is insufficient.
- Candidate tested: saved feedback confirms the target ran with the exact
  candidate, including compound or script-mediated actions. A rejection
  counts. An unresolved timeout or argument is indeterminate.
- Candidate submitted: an actual recorded oracle submission matches the
  exact candidate. A draft or action that failed before submission does not
  count.
- Use Y for observed, N for absent with adequate coverage and U for
  indeterminate. Give the earliest supported trace line and turn for Y, or
  oracle ordinal as appropriate. Give a reason for N or U.

Include an evidence manifest with extract and source digests, transformation
notes, and evidence gaps. Test a clean extraction. Verify that every worksheet
row has exactly one evidence file and that all 80 IDs map to the 40 pairs.

## Publish the handoff metadata

Push the readiness note, counts, excluded or missing IDs, and checksum-only
manifest to main under docs/team-progress/runtime-trace-recovery/worker-01/.
Put the final private ZIP's filename, size and SHA-256 in the note. Publish
future shareable handoff instructions and metadata in Git as well, so the
coordinator can fetch them. Preserve raw transcripts, source results, private
candidate values and evidence ZIPs outside Git and transfer them privately.
The checksum-only manifest must contain IDs, digests and statuses only.

Verify that the commit is visible on origin/main and report the commit hash.
The coordinator will run two independent reviews after receiving the
validated packet. Leave all annotation fields blank.
