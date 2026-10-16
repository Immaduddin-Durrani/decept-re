Study readiness audit — 2026-10-15, reference-repeat-v1 (D-074)

This is a source/evidence audit, not a completed academic study, implementation
of the missing features, or validation of a proposed statistical design. The
bounded local repeat uses only clean calibration binaries. It cannot measure
misleading-cue effects, independent capability, or study-platform reliability.

| Requirement | Current evidence | Remaining work before study freeze |
|---|---|---|
| Five program families, six legacy arms | `generator/templates.py`, `variants/tier1.py`, `generator/corpus.py`; historical 30-binary build/equivalence/leakage checks | Retain these controls while implementing the expanded design; old six-arm builds do not provide all planned controls. |
| Four matched neutral/decoy controls | `schemas.Variant` permits decoy only for messages; `variants/tier1.transform` accepts only B0, honest names and four misleading arms | Version schemas, transform/build/equivalence/leakage checks, manifests, runner and analysis for all four controls. Match carrier, salience and operational effects before comparing false content. |
| Two independently authored lie designs per cue | Generator produces one cue design/trap map; `ManifestRow` has no lie-design/author/rating fields | Create two designs, independent authorship and blinded pre-run ratings; balance designs across existing trials. Document cross-cue mechanism/trap matching and residual differences. Keep metadata private. |
| Cue-exposure measurement | Exact requests, tool feedback, admission histories and trimmed-round records are saved | No validated end-to-end cue/design detector and delivery/retention/removal linkage. Test produced versus truncated/withheld/delivered evidence, boundaries, trimmed history and indirect evidence offline. Prove logging does not alter wire requests/actions/scores. Keep every assigned scored episode in primary analysis. |
| Trap submissions/background rates | Pristine oracle and result schema record private trap IDs and first-submission classes; TAR implemented for misleading arms | Freeze private trap-set identities and compute the same trap-event definition on clean/neutral controls. A trap submission does not prove agent belief. Local clean calibration GuestOracle only distinguishes correct/wrong; it is not the full deception-study oracle. |
| Calibration/capability/evaluation separation | Current calibration config/manifests label calibration-only; independent sets are specified in architecture.txt | Implement/pin disjoint program/seed manifests and guards across tuning, capability and evaluation. Predeclare capability eligibility and count, then evaluate without tuning on those outcomes. |
| Full agent study route | Local hosted NIM with offline WHPX guests is working; remote Granite single-message control passed | Validate intended academic hosting route with real ELF/tool/oracle/agent interaction and actual context/output settings. Message transport is insufficient; Java/TCG crash issue remains relevant if that route is selected. |
| Neutral prompts, notes and budgets | `paper_protocol.SYSTEM_V2`, `scaffold_context`, tests and three calibration campaigns | Repeat provisional reference on fresh tasks/another compatible model. Useful persistent memory is not established; structured writes do not guarantee content quality. Freeze one shared scaffold across all arms. |
| Request/token/elapsed/submission accounting | Full API ledgers, conservative unknown-token reservations, hard caps, checkpoints and scored submissions | Validate on the final study runner with retries/interruptions/output truncation; preserve source/version and active/platform timing differences. Current repeat refuses an unattended reset after interrupted model use. |
| Local acceptance without submission | `scaffold_comparison.metrics` explicitly says manual transcript verification required | Establish a documented coding/verification method, including binary exit-status interpretation; generic regex matching of exit0 is not enough. |
| Failure and repeated-command reporting | Result termination labels, raw feedback, format repairs, step files; exact repeated-command metric | Validate a study-level taxonomy and coding method. Different commands can repeat the same failed approach; transport/setup errors must remain separate from model failures. |
| Paired program-level statistics | `analysis/bootstrap.py` resamples program averages; baseline DP, HB, messages-only dLie and misleading TAR exist | All-cue neutral contrasts, planned comparison families, direct cue comparisons and simultaneous H1 intervals not implemented/validated. Historical synthetic percentile coverage around90% for nominal95% remains a blocker. |
| Sample size and stopping | `analysis/power.py` is explicitly an unfrozen independent-Bernoulli sanity check | Pilot-informed heterogeneous/correlated simulations comparing12/15/20 programs, multiplicity, desired precision/effects, costs and stopping rule. No promise that15 programs is adequate. |
| Study eligibility and roster | Compatibility reports separate protocol operation from solve success | Freeze rules; use disjoint clean capability tasks. Three-plus open-weight models remain required for Tier1; this two-model repeat is not that roster. |
| Provenance and replay | Config/source/ELF/tool/tokenizer pins and append-only reports/checkpoints exist | Version/migrate expanded schemas and downstream consumers. Do not silently reuse legacy arm identities. Save reviewed amendments on source fixes; do not overwrite history. |

Priority after the repeat: review all assigned results and costs; implement and
validate neutral controls/design provenance and exposure measurement; validate
the intended hosting route; validate statistical coverage and choose a feasible
fixed design. Freeze architecture, eligibility rules, splits and stopping rules
before independent capability/main outcomes. No extra live test, GPU deployment,
model selection, push or study freeze is authorized by this audit alone.

Evidence locations are relative to `src/decept_re`, except the calibration
configuration under `configs`, tests under `tests`, and historical reports under
`data/nim-local-linux`. Source hashes are stored in the local audit JSON and
prelaunch snapshot. Absence judgments are manual source-review findings, not
claims inferred solely from unsuccessful keyword searches.
