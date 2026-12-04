# Supporting material: misleading cues in reverse engineering

This package accompanies the paper in `overleaf-main.tex`. Study 1 is the
historical Tier 1 campaign (900 selected outcomes); Study 2 is the separate
Nemotron warning-and-verification experiment (80 recorded outcomes). These
datasets must not be pooled. The submitted paper PDF is supplied separately;
an older repository PDF is deliberately not packaged as the current paper.

## Start here

1. Read `RESULT_EVIDENCE_MAP.csv` to locate the records behind each paper table,
   figure and principal quantitative statement. Stable LaTeX labels are used
   because printed table/page numbers change with layout.
2. Run the following using Python 3.10 or newer. Only the standard library is
   required; no credentials, installation, network, model, GPU or VM is needed.

   ```powershell
   python -B verify_support.py --out ../decept-re-verification
   ```

   This checks the package SHA-256 manifest, runs six analyses, and checks 29
   regenerated outputs byte for byte. It writes `VERIFICATION.json` and saved
   stdout/stderr outside the evidence directories. The separate source tree
   contains historical launch tools; do not run them to verify this package.
3. Inspect `evidence/original-screenshots/` and its provenance index, preserved
   status-log extracts, originating-host reports, and both result-lineage CSVs.
4. Consult `DATA_AND_PREPROCESSING.md`, `ENVIRONMENT_AND_REPRODUCIBILITY.md`,
   `SOURCE_AND_HISTORY.md`, and `SUBMISSION_REQUIREMENTS.md` for interpretation,
   code/dependency history, verification boundaries and remaining gaps.

## Contents

| Path | Purpose |
|---|---|
| `supplement/` | All 900 Study 1 and 80 Study 2 outcome rows, selected analysis outputs, frozen prompts/configuration, review worksheets, continuation flags and provenance |
| `reproduce*.py`, `verify_support.py` | Offline analysis and exact-output verification |
| `evidence/` | Saved originating-host reports, source/result hashes, sanitized written logs, original recovered execution screenshots, and audit coverage |
| `source/` | Computational source snapshot, pinned requirements, Windows portable worker and selected operating/reproducibility documentation |
| `collection-prompts/` | Self-contained follow-up audits for Hamza's and the RTX 5080 PCs |
| `SOURCE_COMMIT.json` | Git commit, source-tree binding and manuscript hash recorded by the package builder |
| `FILE_INDEX.csv`, `SHA256SUMS.txt` | Package inventory and integrity checks |

## What the evidence establishes

The exported outcomes and saved source reports reconcile all recorded cells and
reproduce the reported analyses. Ten original execution screenshots and 38
sanitized historical written-log extracts provide additional execution evidence.
Screenshots are illustrative, often show interim campaign progress, and are not
the source of final aggregate totals. Each original image's bytes and chat
record are indexed. A chat upload timestamp does not establish capture time.
Any new image rendered from preserved text is separately identified in the
index as a later display of that text; its caption is “Preserved experiment logs”.

This PC currently verifies 402 selected Study 1 original-result hashes and 24
Study 2 original-result hashes/outcomes. Other hosts' outcomes are represented
by their saved reports; they have not been independently reverified on those
PCs during this audit. Four Study 1 outcomes remain summary-supported without
their original final result/transcript. These limitations are retained in the
paper, data flags and `GAPS.md`. Computational reproducibility does not recover
missing original records or establish full protocol conformity.

Private model conversations, request/response streams, accepted inputs, VM
images and credentials remain in the original private evidence stores. No
experiments were rerun and no original evidence was deleted, reconstructed,
relabeled or overwritten to create this publication package.

AI assistance is disclosed in the paper's Acknowledgment. The authors remain
responsible for the analysis, evidence, interpretation and final text.
