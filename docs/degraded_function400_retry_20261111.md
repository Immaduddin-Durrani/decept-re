# Degraded NIM function retry — 11 November 2026 PKT

User-approved prospective infrastructure retry change, installed on Hamza's portable Windows runner. It applies to all three frozen model clients on this PC. Other hosts' installed runtimes have not been changed.

The failed Muse invocation for `cda76d738faea989` returned HTTP400 with `validation.detail` equal to `Function id '<UUID>': DEGRADED function cannot be invoked`. The provider reported an unavailable serving function. The existing adapter did not classify this response as transient and retained an infrastructure-NA result. This change improves handling; it does not repair or prove recovery of NVIDIA's service.

The classifier requires an integer HTTP400 status, a structured validation object and that exact complete detail string with a UUID. Ordinary validation errors, authentication failures, missing/malformed details and arbitrary ValueErrors still stop immediately. No partial response becomes executable. Each recognized failure emits `RETRY_AFTER_DEGRADED_FUNCTION` and uses the existing retry wrapper:

- At most four transport attempts per turn/visit, including reviewed prior attempts.
- Two distinct keys: primary/backup/primary/backup, waits30/60/120seconds.
- One key: reuse it, waits60/60/120seconds.
- All waiting, requests and unknown-usage reservations remain within original episode allowances.
- Exhaustion sets the existing transient-exhausted flag, allowing verified full-state deferral; if safe state cannot be saved, the existing halt remains.

No academic prompts, models, parsing, context/generation caps, turn/token/time limits or scoring changed. The exact failure is added to both transient classification and the retry branch, and its event is included in the reviewed first-turn attempt guard. Existing transient cases remain unchanged.

Ten offline unit tests cover exact/negative classification, generic400/auth rejection, one/two-key order and waits, four-slot exhaustion, carried attempts, unknown reservations, unchanged messages/seed, early success, deadline limits and legacy transient cases. The tests use fake transport and clock; they make no API calls, launch no VMs and do not sleep. Source/assets and the separately migrated foreign-retention seal were verified. All142 historical completed result files, the original failed result, ledger/index, assignments and saved pause receipts remain unchanged.

Source amendment: `portable-source-amendment-hamza-degraded-function400-v22`; exact v21 parent archived unchanged. Existing recovery plans, consumed one-shot claims and qualification receipts are preserved. Installing this fix does not make the current infrastructure-NA ledger entry claimable, authorize a recovery, or extend the consumed qualification waiver. Any continuation needs its own reviewed evidence/code binding and must retain the first failed attempt,20,480-token unknown reservation, consumed time and deferred state. No qualification, probe or study episode was launched during this fix.
