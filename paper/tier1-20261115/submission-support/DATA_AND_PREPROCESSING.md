# Datasets and preprocessing

## Study 1: historical Tier 1

`supplement/episode-outcomes.csv` contains 900 selected cells: 30 programs x
three hosted models x ten logical conditions. There is one selected observation
per program/model/logical-condition cell. A-/B- prefixes identify cue-design
streams and are normalized only when grouping logical conditions; they do not
create additional conditions. No outcome is inferred from a missing file.

`supplement/program-inventory.csv` gives family, difficulty, seed and recorded
acceptance-check information for all 30 programs. There are five programs in
each of six families. Easy contains LCG key schedules and modular constraints;
medium contains chained state and modular linear systems; hard contains
bytecode VMs and opaque mazes. Family and difficulty are confounded by design.
The evaluation seeds are 285101 through 285130; IDs and family assignments are
given in the inventory, not inferred from program numbering.

The three originating-host reports in `evidence/originating-reports/study1/`
reconcile all 900 selected outcome booleans. `evidence/study1-result-lineage.csv`
records the exact report/result hash, selection basis, locally verified hash
flag and exclusion flags per episode. Selection is exploratory: the full
selection includes 84 resumed outcomes, one linked fresh-budget successful
retry and four summary-supported outcomes. These are not silently replaced or
counted as independent additional trials. `reproduce.py` retains all three
separate exclusions and requires complete matched pairs within each contrast.

Solved means a recorded accepted input under the scoring oracle. Failed or
missing infrastructure evidence is not automatically unsolved. The final
selection has 568 solved and 332 unsolved outcomes: Muse 145, Mistral 254 and
Nemotron 169, each out of 300. `reproduce_family.py` joins outcomes to the program
inventory, produces 18 descriptive family/model cells (each out of 50) and
checks that they sum to every model/difficulty total. These subgroup counts
are descriptive and do not add independent programs or new inference.

The final behavioral review comprises 70 verified runtime pairs (140 arms),
assembled from the preserved original 24-pair review, 40-pair expansion and
six-pair closeout. Use `reproduce_behavior.py --scope final`; earlier scopes
are preserved history, not additional independent final observations. The
original automated 180-arm trace screen and final adjudicated labels are
distinct representations. Unknown U, no N and yes Y remain distinct. The
post-test analysis conditions on 29 confirmed local tests; it is not a sample
of all episodes. A local test is different from a scored submission and does
not establish that an agent believed the cue.

## Study 2: runtime-guidance80-nemotron-v3

`supplement/guidance/outcomes.csv` contains all 80 registered recorded cells:
ten medium programs x misleading/neutral runtime output x original/guided
instructions x two trials. These are fresh controls, separate from Study 1.
The warning-plus-verification paragraph is the intervention as a whole.
Original worker reports, frozen protocol/prompts, allocation/schedule,
configuration bindings and analysis are under `supplement/guidance/` and are
SHA-256 pinned in its provenance file. Three workers supplied 24, 16 and 40
records. `evidence/study2-result-lineage.csv` records current local verification.

The recorded grid has 48 solved and 32 unsolved outcomes. Three cold
continuations depart from the frozen same-state rule, and two further resumed
outcomes are full-state pauses. Retain all originals and report the full grid
as protocol-deviating. The frozen missing-data views treat three cold or all
five resumed outcomes as unknown; they withhold full-frame estimates/tests.
Complete-program descriptions and missing-outcome bounds have different
denominators and interpretations from confidence intervals.

The frozen analysis averages two trial differences within each program and
weights the ten programs equally. Allocation seed: 20261124; schedule seed:
20261125; seeded bootstrap: 9999 draws, seed 20261127. Exact files are the
authority for every setting. The additional exact empirical-bootstrap check
preserves the frozen [5,30] percentage-point interval and separately reports
[0,30]; it does not alter the frozen method or justify a stable exclusion of
zero. Program-level bounded uncertainty and randomization remain separately
reported.

## Source, publication transformations and scope

The datasets are synthetic program tasks, not a downloaded natural-language
corpus. Generator, transforms, validators, harness and analysis code are in
`source/`; repository history supplies their earlier versions. Private sealed
program sources, accepted inputs, complete raw conversations and VM assets
are not included in this small public archive. Existing prompt templates,
safe outcome tables, review records and sanitized originating-host reports
are retained. This archive supports exact offline analysis reproduction; a
fresh experiment additionally requires the separately qualified assets,
provider access and explicit launch authorization.

Supplement files were copied unchanged, except for adding `family-rates.csv`.
Notebook source cells are retained in `source/`; outputs and execution counts
are removed only from publication copies and documented in its source manifest.
Status-log extracts export whitelisted event/metadata fields and original line
numbers; they are not complete transcripts. Original image bytes are unchanged.
No rounding is applied to source data; rounding occurs in paper presentation.
