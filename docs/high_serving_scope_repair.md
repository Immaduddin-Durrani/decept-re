The 8K-generation run `2a9d1876e74845069f874d50e8b73275` failed its first
interface diagnostic after 24 valid command turns. Super completed the marker
and multiline file operations, then began reverse engineering instead of making
the required literal `wrong` submission. No clean task or GLM episode started.

Cause: the diagnostic retained the higher-priority solving system prompt and a
task workflow saying triage/derive/test/submit. Its user-level diagnostic request
conflicted with those instructions. The task also displayed stale 16K-context
and 4K-generation numbers despite actual 20K/8K enforcement. This does not show
an API truncation, VM or RAM failure in this run.

Fix: use a serving-only system/task prompt with the same JSON format and
escaping guidance, environment restrictions and submission schema. The objective
is exactly the marker, multiline file roundtrip and deliberately wrong pristine
oracle submission. There is no binary-solving instruction or requirement to
find an accepted password. The unchanged gate still requires all three live
components and the file-content/multiline checks. No host command rewriting,
automatic submission, fabricated success or retrospective gate waiver occurs.

The corrected interface diagnostic gets at most six model turns, enough for
three operations plus the existing bounded format repair path and a spare turn.
Keep its existing 1800-second wall, 200K-token, three-submission and 8K-generation
ceilings. Clean tasks keep 24 turns. This prevents another 24-turn diagnostic
detour without reducing actual clean capability budgets.

Clean system prompts and solving guidance remain identical. The only clean task
text changes replace stale budget labels with the actual 20,480 context and
8,192 generation values. All profiles, retries, binary assignments, secrets,
24-turn clean budgets, oracle and eligibility rules remain unchanged. All new
configuration/episode identities reflect the declared prompt-scope revision.

Reuse all six compiler-checked binaries, both unchanged bases, repaired metadata
and isolation evidence. Retain the two terminal Super diagnostics, including the
successful partial interface observations, their full histories and all 28
requests / 200,055 reported tokens / 58,063 reasoning tokens (a completion subset).
An exhausted 24-turn episode has no turn allowance to resume. A fresh diagnostic
tests the corrected prompt; it is not represented as a continuation of that
terminal episode. One corrected Super diagnostic and GLM's first diagnostic must
pass before ten still-unattempted clean episodes. No repeat-until-pass loop.

Charge 2948.828 seconds already spent plus a 180-second preparation reserve
within the same eight-hour cap, leaving 25,671.172 seconds (about 7h8m), including
the unchanged 180-second export reserve. At most 1,412 requests and 2,799,945
reported-plus-reserved tokens remain. No allowance reset, model/API call or
VM launch occurs during preparation. Everything remains sequential, with the
same advisory memory policy and emergency stop.

```powershell
& 'D:\Comsec\Project\scripts\resume_and_monitor_high_scoped_qualification.ps1'
```

The viewer prints the new output directory and terminal result. Ctrl+C stops the
viewer only. Another failure requires review; no Tier 1 launch or freeze follows
automatically. Statistical repair and Step5 qualification remain separate work.
