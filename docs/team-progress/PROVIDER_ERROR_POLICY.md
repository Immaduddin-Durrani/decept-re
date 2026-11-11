# Shared provider error policy

All three runners load portable/tier1_windows/retry_client.py and pause_runtime.py. Portable workers use runner.py. The original PC uses tools/route_screen/tier1_emh_handoff_assigned_run.py. Both dispatchers now skip a model after a confirmed outage deferral.

Exact HTTP400 Function id UUID DEGRADED function cannot be invoked causes immediate full-state save and deferral with model cooldown through the current window. Ordinary HTTP400 handling is unchanged.

Exact HTTP503 validation.message content safety screening is temporarily unavailable uses at most4total attempts. Dual-key waits are30/60/120seconds,alternating primary/backup. Single-key waits are60/60/120seconds. A valid numeric or HTTP-date Retry-After increases the wait. If the required wait cannot fit original time/token budgets,or all4attempts fail,save/defer and cool down that model for the rest of the window. Other503bodies retain review handling. All unknown reservations and request costs remain charged.

Rollout:fetch latest main on every PC at a stopped boundary. Apply the shared retry,pause and appropriate dispatcher changes with the updated source manifest. Verify existing checkpoint/receipt bindings before launch. Previously sealed recovery plans require a new reviewed version if their source hashes changed. Old evidence stays immutable. The coordinator verified worker03offline;remote live adoption is not yet evidenced. No separate503fix was published by the other workers at preparation time,so this is a new common implementation.

Worker03 uses scripts/resume_equal_tail_worker03.ps1 -Hours24. Its new sealed plan includes both the Super503failure and the Muse reviewed continuation skipped by cooldown.
