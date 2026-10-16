Kimi HTTP410 diagnosis (2026-10-16)

Cause confirmed by two small, user-authorized local requests. Both the minimal
message and a fixed synthetic JSON protocol check returned HTTP410, with the
provider stating that `moonshotai/kimi-k3` reached end of life at
2026-10-15T08:00:00Z (15 October,13:00 Pakistan time) and is no longer available.
The authenticated model catalogue returned200, omitted Kimi and listed Super.
Listing Super is not a fresh inference compatibility test.

These checks sent only fixed generic text, never a saved startup payload, binary,
source, answer, task evidence or private author/rating materials. Automatic
approval review rejected the initial saved-payload diagnostic; the revised
generic-only diagnostic was approved normally. One direct-script import failed
before bookkeeping/network activity; a CLI regression now covers that path.
No denied action was performed. No credential was printed or placed in payloads.

The provider's current public API reference still lists the same model ID and
endpoint, so documentation alone did not establish availability:
https://docs.api.nvidia.com/nim/reference/moonshotai-kimi-k3-infer
A first-person report dated15October also requests Kimi's return, but is only
corroborating user evidence, not the basis for our retirement finding:
https://forums.developer.nvidia.com/t/kimi-k3-availability-request-on-nvidia-nim/385924

Local evidence: `data/nim-local-linux/reference-repeat-v1/diagnostics/kimi-410-v1/`
contains catalogue/minimal/synthetic-json records, fixed synthetic requests,
evidence hashes, durable accounting journals, clock and SUMMARY.json. No further
call or retry is justified to rediscover the same410. The diagnostic refuses
automatic repeated invocation. Original APIs/results were not overwritten.

Accounting: prior startup rejection conservatively reserves16384 in both its
child and global ledger. Two new diagnostic POSTs each reserve16384 in the
global ledger; provider actual usage was not reported, so it remains unknown.
All original396037reportedtokens remain unchanged. Global requests81=>83,
unknown49152=>98304; original300request/2.2Mtoken caps retained. Diagnostic time
0.92s charged to original repeat clock3938.73=>3939.65s, leaving6860.35s
(~114.34min, including180s export reserve),217requests and1705659reported-plus-
reserved token headroom. No new solving episodes; all six original final rows,
requests, checkpoints and transcripts checksum-verified unchanged.

Local code fix: retain bounded, redacted410 detail instead of discarding the
provider explanation. Stop without retry or fallback and conservatively reserve
unknown usage once for sent410requests. Tests reproduce the previous missing
detail/unreserved failure and verify redaction and no retry. Auth401/403 body
handling is unchanged. Changes require a new reviewed source amendment before
any future campaign continuation; current source/config guards remain closed.

This fixes error reporting/accounting, not NVIDIA's retired service. Do not
change keys, reasoning settings, prompts, budgets, routes or tokenizer pins in
an attempt to conceal a model/provider substitution. Four original cases stay
pending. Options requiring an explicit recorded plan are: another verified
provider for the exact same Kimi weights (new serving identity/validation and
unpooled provider comparison); a replacement model in separate versioned
calibration; or only the two unchanged Super cases while Kimi stays pending.
Old Kimi results remain identified as Kimi; never label another model as Kimi or
claim the original ten-case comparison completed with substituted rows.

Completed45-binary technical control gate and80offline exposure fixtures remain
valid under their saved source/artifact identities; they are not rerun merely
because inference availability changed. Human review materials and all remaining
Tier1/platform/statistical/independent-authorship requirements are unchanged.

Update D-078/D-079/F-159: user authorized a researched replacement. Kimi is
removed from the active NIM roster. GLM's generic checks timed out at30/90
seconds; prospective Ultra-high also timed out at90 seconds. No successful new
availability gate or solving launch. See docs/nim_retirement_recovery.md for
preserved failed attempts and final86-request/147456-unknown-token accounting.
