# Statistics file-handling continuation — 2026-10-19

Version `file-continuation-v1`. This is a reviewed continuation of `58769253515741c09403c6c37c071ca9`, not a new statistics allowance or a change to the statistical method.

All three original workers failed when replacing `PROGRESS.json` while a monitoring reader had the destination open. A held-reader test reproduced Windows error 5 with the original writer. The failed run's files, sealed source, input evidence and numerical settings remain unchanged.

The continuation publishes live progress only by appending to `PROGRESS.jsonl`; the controller reads the last complete line. A partial final line is ignored until completed. There is no live snapshot to rename while readers hold it. Result/checkpoint JSON remains atomic, with unique owned temporary files and sharing-violation retries bounded to six seconds. Permanent failures still stop and preserve evidence; no host permissions or safeguards are weakened.

Reuse the saved complete prefixes without recomputation: previous LOW 139/162 cells, measured HIGH 120/162, assumed proposed roster 62/162. These are 321 complete cells and 642 method-report rows, leaving 165 cells. Preserve their exact report objects in the combined output and retain copies of the source records. Two partially computed cells have no persisted aggregate counters/RNG state; restart only these incomplete cells from their original deterministic cell seeds. Their old runtime remains charged, with no claims that unpersisted replicate state was recovered. Every cell still has exactly the same 1,000 declared replicates, not an enlarged or selectively replaced sample.

The original global cap is 10,800 seconds, including the unchanged 180-second export reserve. Carry forward 94.797 seconds and charge an additional conservative 600-second implementation/review/test reserve: cumulative initial charge 694.797 seconds, leaving 10,105.203 seconds. Each input's original 4,500-second cap also carries a conservative charge equal to its recorded submit-to-finish duration plus one second, which bounds its earlier calculation time. It does not receive a fresh 75 minutes. New process CPU ceilings are bounded by the remaining global time too.

Keep three calculation workers, one numerical thread each, the shared 1.5 GiB worker-tree memory cap and the critical 256 MiB/5-second host stop. Zero VM launches, model/API calls or provider quota. Preserve the Step5 transfer assumption, algorithm trap-rate NA, declared scenarios/seeds/effect sizes, familywise correction, power/width targets, template/design balance rules and 1,800-episode planning ceiling. No estimator adoption, freeze or Tier 1 launch is implied.

Launch and monitor:

```powershell
& 'D:\Comsec\Project\scripts\resume_and_monitor_statistical_repair.ps1'
```

The command prints a new directory under `data/tier0-statistical-repair/runs`. Expected runtime is roughly 1–10 minutes based on the short original attempt; this is an estimate, not a guarantee. It rejects a changed allowance instead of repeating work. Ctrl+C stops only the viewer. Keep both old and new directories, the final `SUMMARY.json`, input-specific reports, retained report copies and supervisor clocks. A completed run may still report no feasible design; review coverage/power/size conclusions before readiness or freeze.
