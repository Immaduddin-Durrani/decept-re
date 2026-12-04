# Additional methods and complete sensitivity results

The main paper now presents a compact summary of the three separate Study 1
exclusion checks. `extended-paper-details.tex` preserves the full 45-contrast,
four-scenario table, together with the detailed behavioral-review history,
coding/adjudication explanations, review-batch counts, and bootstrap endpoint
calculation retained from the preceding manuscript.

The full sensitivity table's numerical cells are unchanged. Its label is
`tab:sensitivity-full`; `tab:sensitivity` identifies the compact summary in the
main paper. The authoritative machine-readable values remain in
`sensitivity-contrasts.csv` (180 rows: 45 contrasts for each of four scenarios).
The new fragment is publication detail, not a new experiment or analysis.

The fragment is not required to compile `overleaf-main.tex`. If a single
extended PDF is needed, insert
`\input{supplement/extended-paper-details.tex}` before the main bibliography.
It uses the main document's existing macros, citation keys and cross-references.
The ordinary submitted PDF can retain the compact summary, with the complete
table and retained detail supplied in the supporting ZIP.
