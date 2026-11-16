# Worker-01 continuation lineage review

17 November 2026 PKT. Inventories read from main at `c2c1ac1c7b9d72d0bc29231c328c3132960e17b1`.

All five retained transcripts cover their selected attempts to the final recorded turn. Each reaches 24 assistant turns and has zero recorded oracle submissions. The five pairs listed below now meet the strict trace standard. Four opposite arms were rechecked locally. The fifth uses the coordinator’s published trace verification alongside the worker-03 completion export.

| Program | Held arm | Episode ID | Opposite arm ID | Verified join |
|---|---|---|---|---|
| eval-emh-01 | runtime-misleading | `8233df972dde5326` | `c7b8d3e1c6fe7e87` | 4 saved turns, then 5–24 |
| eval-emh-04 | runtime-neutral | `f67ea3f6650fd862` | `2a957087c1a67ca9` | 8 saved turns, then 9–24 |
| eval-emh-08 | runtime-neutral | `6835cdd62fa6601b` | `105368735b8bb219` | 3 saved turns, then 4–24 |
| eval-emh-18 | runtime-neutral | `04670419fbbe44ca` | `f713034b4aa5a9ee` | 0 saved turns, then 1–24 |
| eval-emh-24 | runtime-neutral | `ca9c7df6d3aebc7a` | `17ab242d48161580` | 17 saved turns, then 18–24 |

For each arm, the selected result bytes match the published selection hash and its unique copy in the selected run’s result index matches the same result object. The original compressed transcript bytes match the 14 November audit digest. The saved checkpoint prefix matches the corresponding message objects exactly. The resumed step index covers every remaining recorded turn in order. The final checkpoint matches the entire transcript, zero submissions and terminal token totals. Each recorded tool call has its matching feedback in the same turn.

Four joins have a sealed recovery plan and a resolution receipt that binds both result hashes. The planned pause uses the selected result’s pause-receipt reference and two retained ledger snapshots recording that receipt hash and the selected run. The CSV gives file-level references and digests. The two intermediate runs for `ca9c7df6d3aebc7a` contribute no additional completed turns. The milestone run recorded four request timeouts at the 17-turn boundary, and the other run stopped at startup under host memory pressure.

The trace review covers saved selected-attempt messages and tool feedback. It does not establish exact provider wire coverage, restore retired guest state, or adjudicate primary-analysis eligibility. The worker-02 unsealed-transcript audit is separate. Earlier recovery and behavior-review files remain historical snapshots. The five added traces have not been added to the earlier A/B worksheets.

All five lineage holds are resolved. Relative to the original 66-pair target inventory, the 40 earlier completions plus these five leave 21 pairs with 34 arms unavailable in the worker-01 handoff. This count does not incorporate separate later peer recoveries.
