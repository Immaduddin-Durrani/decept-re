# Project storage audit and calibration review — 20 October 2026

Source/handoff publication to main succeeded first at e422b33ade221d4989be9c2553b90409ad15730c. The batch contained228small text files, about2.78MiB; no run data, images, snapshot archives, PDFs or credentials were uploaded.

The complete read-only inventory scanned201,808files with no access errors, about19.05GiB of logical file data. FILES.jsonl and SUMMARY.json under data/storage-audit/root-20261020 preserve the full snapshot. Active images can grow/disappear during normal case execution, so these are timestamped inventory sizes, not a fixed current disk total.

| Largest categories before cleanup | Logical size | Disposition |
|---|---:|---|
| Difficulty/budget calibration | 7.80GiB | Active owner and pinned older inputs protected |
| Exact stopped-snapshot archive | 3.38GiB | Required preservation source; kept |
| Earlier HIGH qualification | 2.38GiB | Canonical environments and historical evidence; kept |
| Local Linux assets/downloads | 2.36GiB | Exact environments, distributions and tokenizers; kept |
| Old Kaggle publication payload copies | 1.08GiB | Four duplicate image/kernel copies retired with exact copy recipes |
| Active Python environment | 0.51GiB | Kept |
| QEMU connection diagnostics/fixtures | 0.35GiB | Kept unless exact reconstruction proven |
| Role diagnostic images | 0.31GiB | Two exact-reconstructable images retired; nonmatching originals kept |
| Git metadata | 0.03GiB | Kept; source publication did not introduce large blobs |

Cleanup retired6files,1.283GiB, after exact reconstruction proof. It excluded27,641review-chain pinned paths plus the entire active owner. Canonical environment and active static plan/manifest hashes were rechecked unchanged. Actual restore commands for a copied kernel and a compressed image+overlay passed. Three diagnostic images, about0.307GiB, were retained because byte-exact reconstruction was not established. Small test fixtures, runtime installations, old source copies, exact distribution downloads and all research evidence remain. Disk free after cleanup is about17.68GiB and varies with VM scratch lifetime. The active run's allowances and generated evidence were not edited.

Restoration metadata: data/storage-audit/root-20261020/retirement/README.md. Prior retirement recipes and the stopped-snapshot block archive remain essential inputs, not expendable caches. This source-only Git publication is not a backup of ignored research data.

## Completed-run outcomes and failure investigation

Latest terminal run8502466a78714105909a405440d6ea91 has12completed slots:10solved,2valid unsolved. Super4/5,GLM3/4,Step5 3/3. There are48slots still to execute. The retained Super first solve and resumed second solve retain their declared ancestry.

* Super cal-budget-016 (P4rolling_checksum,length16,rounds8) hit48turns in38.9minutes. The actual raw API replies contain32commands consisting only of cd /work. No candidate was submitted. It spent434,707reported tokens, below1.1M, and had no length stops or dropped context rounds. This was an agent command loop and binding turn limit, not proof that the task requires more than48productive turns. Step5 and GLM solved this same program. Preserve the valid unsuccessful result; do not rerun it selectively or change prompts mid-batch.
* GLM cal-budget-010 (P2decode_compare,length8,rounds2) stopped at13turns after its third prose-prefixed response violated the JSON command contract. The fixed allowance permitted two format repairs. It made no submissions, spent97,742reported tokens and35.7minutes, and had no generation-length stop or dropped context rounds. This is a protocol-compliance failure under the declared interface. Emulator-script errors and incorrect intermediate constraints occurred, but the immediate stopping cause was the format limit.

The campaign then stopped BEFORE episode13model work, while starting Step5 cal-budget-005. Guest boot log says Kernel panic: IO-APIC + timer doesn't work. Generic wrapper error: SandboxUnavailable: VM transport unavailable. This was not the critical-memory stop; startup headroom recorded about5.68GiBphysical and amplecommit. The exact interrupt/timer failure trigger remains unestablished. Preserve all12results and prepare a reviewed zero-API boot investigation/continuation separately; no backend, kernel flag, budget or model setting was changed in this audit.

## Updated runtime estimate

Eleven newly completed cycles after reuse of the first solve averaged15.43minutes including case preparation. At that observed rate,48remaining episodes require about12.34hours of additional active runtime, about17.0hours of total charged campaign time. A cautious working range is10-24hours remaining, approximately15-29hours total. This early sample spans all3models but is not a guarantee about later presets, service outages, boot reliability or solve counts. The campaign is currently stopped, so the estimate applies after a safe reviewed resume; downtime is excluded.

Campaign spending at terminal:4.65hours charged,115.35hours left of the unchanged120-hour cap;166requests,1,009,821reported tokens and122,880unknown-reserved tokens. The allowance is ample at the measured pace; infrastructure reliability is the immediate blocker. No Tier1orCues launch, automatic setting adoption, model replay or additional provider workload occurred.
