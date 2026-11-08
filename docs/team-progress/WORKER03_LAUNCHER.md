# Worker-03 reviewed launcher extensions

These opt-in flags apply only to portable worker-03 and their exact locally
reviewed episode evidence. They do not authorize another worker or fresh replay:

| Flag | Episode | Retained continuation |
|---|---|---|
| ReviewedInterruption | 85e43c377c152cd3 | Cold,unknown turn8tool outcome;turn9next |
| ReviewedMistralStream | 72ac9135786436fd | Cold,checkpoint10;failedstream/accountingretained |
| ReviewedReboot | 5eb4c49dc2595096 | Cold,unknown turn3tool outcome;turn4next |
| ReviewedReboot2 | 4c870595a406f919 | Cold,unknown turn13outcome;sourcefilesonly,bucketdatalost |
| ReviewedDns | cbea17cb2b10e0b7 | Zero completedturns;retry firstrequest after preuploadDNSfailure |

Use one recovery selector per launch. ReuseVerifiedGates remains explicit;
revalidation checks historical local VM/API receipts,unchanged host/runtime/
transport bindings and only reviewed source differences. No fresh qualification
pass is fabricated. Default qualification policy remains in place.

The shared launcher also preserves worker-01's existing ReviewedDisconnect
route and heartbeat diagnostics. Other workers should not invoke worker-03
recovery flags. Exact sealed local evidence must exist;private evidence is not
included in Git. Plan preparation/checking makes no VM or API calls. Launch is
separately authorized and user-executed. Scientific turn/token/submission/time
limits are unchanged. Four known foreign execution IDs remain held,with ledger
states unchanged,until reconciliation.

Every recovery has an exclusive one-use launch claim;preserve it on failure.
Do not delete claims,reset statuses or replay solver commands. Existing plans
seal source hashes:do not pull changed runtime code into an active window or
silently reseal old attempted plans. Reconcile version/binding changes between
windows. This publication does not replace this PC's active checkout.

Validation:local source paths have previously been exercised by user-run checks
and windows;the newly combined worker01/03 publication variant has been reviewed
statically,not executed or qualified here. Run relevant offline tests before
adopting it. Do not represent it as a new qualification receipt or crash fix.
