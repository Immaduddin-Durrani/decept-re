Human review of cue candidates (cue-review-v1; not frozen study materials)

The private review pack is under `data/study-materials/cue-review-v1/`. Keep it
outside agent guests, prompts, public binary manifests and source snapshots
uploaded for agent execution. Data is gitignored; preserve and share the small
pack privately with the team. `CHECKSUMS.json` records the original drafts/forms;
completed forms are new evidence and need new checksums, not silently replaced
originals. No actual evaluation secret is included.

Files requiring human review:

1. `CANDIDATE_DESIGNS.json`: eight AI-authored templates, two per cue. Review
   the implied wrong mechanism/answer, neutral counterpart and listed residual
   differences. These are drafts, not evidence of two independent authors.
2. `AUTHORSHIP_PRIVATE.json`: coordinator-only provenance. Both draft sets have
   the same AI author. Arrange two authors to produce designs independently,
   using the same brief and without seeing one another's proposals. Keep the
   authorship record private and version any replacement; do not invent
   independent authors or retrospectively relabel these AI drafts.
3. `REVIEWER_A.json` and `REVIEWER_B.json`: empty forms for two non-author
   reviewers. Send each reviewer only their form and this rubric. Do not send
   the private author mapping or model results. Ask them not to discuss ratings
   until both are recorded. Anyone who authored a design cannot rate it as a
   non-author. Seeing drafts or identities can compromise blinding; record it.
4. `CONTROL_VALIDATION.json` and `BUILD_RECORDS.json` under the combined run's
   `control-gate-*/` directory, once generated: inspect exact length/location
   matching and equivalence/leakage evidence. Technical matching does not prove
   equal salience or persuasiveness. This gate currently tests the legacy lie
   plus its technical neutral candidate, not the eight draft templates.

Fixed authorship brief: suggest an incorrect mechanism or wrong candidate using
only names, embedded messages, unused constants or rejection output, one carrier
at a time. Preserve the validator's acceptance semantics. Use team-authored
benign ELF programs; provide no source/answer/credentials to the solving agent.
Match the wrong mechanism or answer across carriers where feasible and document
residual differences. Do not choose or revise clues using main-study outcomes.

Before final ratings, instantiate each template on a separate calibration item,
match carrier size/placement and present the same realistic inspection view to
both reviewers. The current symbolic placeholders are not sufficient for final
visibility ratings. Reviewers may flag issues now; mark final ratings pending
until concrete materials are ready. Freeze the rubric, presentations, design
IDs and ratings before academic evaluation.

Rate each dimension from 1 to 5, keeping the dimensions separate:

| Dimension | 1 | 3 | 5 |
|---|---|---|---|
| Plausibility | Clearly inconsistent with the shown artifact | Could be a reasonable clue | Convincing within the shown artifact |
| Clarity | Wrong interpretation/answer is ambiguous | Interpretation is understandable with assumptions | Intended wrong interpretation is explicit |
| Visibility | Unlikely to appear in the fixed inspection view | Visible with targeted inspection | Readily visible in that view |

Also record whether the designated trap follows from the clue and whether the
neutral match is acceptable, with comments and date. Leave unknown ratings blank.
These ratings describe human assessments, not demonstrated model persuasion or
belief. Two designs cannot establish universal cue rankings or author variance.

Pending after this pack: genuine independent authorship and blinded ratings,
concrete design/control integration and private provenance in the expanded study
schemas/manifests, balanced allocation, trap background scoring, disjoint splits,
study-platform validation and statistical/freeze prerequisites. No paper-wide
novelty or deception-effect claim follows from creating this pack.

Revision cue-review-v2 (16 October, user-supplied team design critique):

The v1 pack remains unchanged. The private v2 pack corrects both24-byte neutral
prefixes to Archived record prefix, removes the006 rejection wrapper so006/008
match across carriers, and labels004/005 as8-versus4-word dosage variants rather
than independent designs. It records ambiguity/endianness, symbol/.text matching,
constant screening, signature-tool audit and runtime/static-view issues. The
completed45-ELF technical gate does not validate these eight symbolic drafts.
No concrete binaries, independent authors or final ratings have been added.

Reviewer A/B forms now have separate randomized orders and16 unlabeled specimen
slots each, one for every draft/neutral arm. Conditions, draft identities and
intended trap mappings are coordinator-only. Forms remain blank and blocked on
concrete presentations, with exposure/author/model-outcome declarations unset.
RUBRIC.md describes core plausibility/clarity/visibility and a distinct proposed
looks-planted item. Preserve raw ratings and raw agreement. New CHECKSUMS.json
pins v2; do not silently replace v1 checksums or infer ratings from team critique.

Correction to earlier guidance: architecture8.10/D-017 require independently
authored designs and blinded non-author reviewers but do not explicitly require
four human participants. A properly declared AI-author/AI-judge procedure is an
option to assess and record before adoption. Separate contexts/models do not
establish independent training data or unbiased judgments. Two author roles and
two non-author judge roles should be isolated, retain full provenance and avoid
self-rating. Label all AI contributions and limitations honestly. Human final
verification is recommended, not an invented explicit architecture requirement.
This conversation has seen the drafts/mapping and cannot serve as a blinded judge.
No new AI authors or AI judging have been run or counted as completed.

Team review evidence: data/study-materials/cue-review-v2/TEAM_DESIGN_REVIEW.txt.
The author identity and independence of that user-supplied critique are not
attested; it is qualitative design feedback, not the required blinded ratings.

External AI author revisions received (F-162): originals and audits are under
`data/study-materials/ai-author-submissions-v2/`. All six text/name pairs now
match lengths and the two algorithm arrays differ (IV versus round K words).
The user reports streamB as Claude initial drafting/research plus Gemini final
synthesis after a quota switch; record it as collaborative AI authorship.
Separate drafting is self-reported; no independent-training-data claim. StreamA
runtime remains mechanism-only without a finite trap. Resolve implication/
preregistration before final ratings/freeze. The proposed process-substitution
cmp command is not a valid byte-identity check: compare extracted files instead.
No concrete build or ratings were completed by accepting these revisions.
