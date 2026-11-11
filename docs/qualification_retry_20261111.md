# Qualification transport retries — 11 November 2026 PKT

User-approved local Hamza qualification change, policy `qualification-same-key-transient4-v1`, source amendmentv25.

The previous qualification used a single transport attempt per simple/history check. Muse timed out before headers after240.297seconds, stopping the refresh despite passing all four Super checks. This change tolerates recognized intermittent transport failures; it cannot repair provider/network unavailability.

Qualification now opts into the existing four-attempt retry wrapper with **the same credential only**, waiting60/60/120seconds when allowances permit. No failover to another key can satisfy a check for the selected key. Recognized transient classes are unchanged from the installed study client, including the exact degraded-function400 response. The905-second total probe allowance, one-hour qualification ceiling, request timeouts and2,000,000-token diagnostic cap remain unchanged. Retries may stop before four attempts when the remaining allowance is insufficient. The diagnostic request cap is6required checks per configured key times4attempts:24with one key,48with two. No study budget changed.

All six strict checks per configured key must pass in the same qualification session. The simple/history messages, seed, token-counter tolerance, serving identity checks and strict `printf probe` acceptance remain unchanged. `printf ready`, malformed replies, semantic errors and ordinary400/auth errors do not receive transport retries. No partial response can satisfy a probe or execute as a command.

Receipts record the first/last request sequence and attempt count for every successful check. Evidence validation requires every counted request, failed-attempt diagnostic and successful complete response/stream. Failed partial streams remain retained without being accepted as successes. Qualification events identify the model and credential index under test; no credential value is exposed. Previous evidence and receipts remain unchanged.

Eleven offline qualification tests plus ten existing degraded-function retry tests pass. These cover same-key client construction for all three models, key separation, strict semantic acceptance, complete evidence coverage, retained failures, partial-stream rejection, bounded retry order/accounting and study-policy regressions. No API calls, qualification runs, VMs or study episodes were launched during implementation.

The held Muse `cda76d738faea989` has a new separately sealed, unlaunched continuation bound tov25. The prior prepared plans remain unchanged. Exact saved initial transcript, first failed attempt,20,480-token unknown reservation, consumed wall time,139completed results and three deferred states remain preserved. The next no-prompt launcher runs matching VM/full-state and streaming qualification before a reviewed12-hour window; if qualification fails, no study starts. No old waiver or consumed claim is reused.
