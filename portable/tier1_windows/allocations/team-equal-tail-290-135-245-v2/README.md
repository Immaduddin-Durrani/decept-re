# Exact equal-tail ownership: fixed IDs

The coordinator authorized these exact next assignments on9November2026. The original queue prefixes remain fixed:Immad290,Hamza135,5080PC245. Final ownership is366/211/323. Exact900-ID ownership is in OWNERSHIP.json;the84transferred IDs are in TRANSFERS.json;per-worker executable-format assignment inventories and hashes are in worker-01.json,worker-02.json,worker-03.json and PLAN.json.

Immad retains his fixed first290IDs and76original tail IDs,including all known started IDs outside that prefix. Hamza retains all135original IDs and receives76untouched Immad IDs. The5080 retains all315original IDs and receives8untouched Immad IDs. Queue order is preserved;incoming IDs append to the recipient queue. All known started evidence and four foreign-ID holds remain with current owners. Model groups can cross worker ownership;no frozen cell changes.

## Adoption by each agent

1. Fetch latest main safely. Keep running windows on their current source and assignment until stopped at the agreed boundary. Do not edit active runner source or reset progress.
2. Use this exact allocation directory;do not independently select new transfer IDs. Verify assignment SHA256 identities from PLAN.json and original-prefix membership. Read actual local ledger/results,not completion-count guesses.
3. Before adopting, compare every outgoing ID against fresh local evidence. All outgoing IDs must still be untouched pending with no attempts or recovery evidence. If any transfer has since started,hold it and report the conflict;do not erase evidence or silently choose a replacement mapping.
4. Install compatible versioned runtime/launcher/adoption support between windows. Existing team_allocation.py pins the old allocation,and guard_original pins worker01total450;these checks need a deliberate reviewed migration,not a changed total alone. Historical source-sealed recovery plans require their own compatible review;never reseal an old used plan.
5. Back up and preserve original ledgers,assignments,results and all partial-state receipts. Remove only verified untouched outgoing cells from the new active projection;retain them in immutable history. Add incoming pending IDs with provenance. Preserve all existing completed/partial cells and original time/token/submission accounting. Verify hashes,900-ID unique coverage and recipient readiness.
6. Publish stopped-host adoption receipts bound to exact assignment hashes. Dispatch transferred IDs only after coordinated adoption prevents duplicate ownership. New windows must name this allocation and correct per-worker file. Saved paused/deferred work remains first;completed results are skipped;unknown interruptions require review.

This publication freezes exact ownership for the next allocation;it does not claim that remote PCs have stopped/adopted or fabricate an activation receipt. Shared outcome snapshots retain original attribution until adoption is evidenced. The older equal-tail planning document is superseded for ID selection by this directory.
