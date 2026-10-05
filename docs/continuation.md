# Continue Immad's work

Updated 2026-10-05. Start by reading every line of
[`architecture.txt`](../PROMPTS%20(DON'T%20DELETE)/architecture.txt), then the
[latest run-log checkpoint](run_log.md#2026-10-05-real-sandboxtools-local-linux-s4).
The architecture owns constraints/decisions/findings; the run log owns evidence
and recovery commands. Avoid copying those details into another status file.

## User context not encoded in experiment configs

- Immad is the first teammate to start implementation. They want experiment
  execution on Kaggle, with source/configuration work kept in the repository.
  Development machine: Windows, project `D:\Comsec\Project`.
- This project's account is **zalzalakhan**, verified through the isolated
  launcher. Another project uses the global account; do not replace or reuse
  its configuration. Use this project's ignored `.env`/`.venv` and launcher.
- Immad reports access to T4 x2. Availability, serving compatibility and current
  quota have not been measured by the CPU run.
- The proposal PDF remains local and gitignored by explicit request. Its
  comparison and unresolved model-count question are in
  [dependency setup notes](dependency_setup.md); do not upload the PDF.
- Work on main and ask before each push. The 2026-10-04 checkpoint authorized
  publication and then paused work. The 2026-10-05 request below explicitly
  resumed sandbox/tool implementation; future pushes still need approval.

On 2026-10-05 Hamza explicitly resumed sandbox/tool implementation. That work
is implemented and locally tested; no push or Kaggle launch has been authorized
by this resumption. Historical account details above must be reverified for the
current operator before any remote action.

The screenshot allocation is the eventual Tier 2 target, not a frozen manifest:

| Member | Hosted work (both shared large models) | Separately served model |
| --- | --- | --- |
| Hamza | Programs 1-8 | Mid/A3B-class, RTX 3090, all 24 programs |
| Immad | Programs 9-16 | Small #1, Kaggle T4 x2, all 24 programs |
| Rameez/Tabba | Programs 17-24 | Small #2, Kaggle T4 x2, all 24 programs |

Each member's planned allocation is 176 hosted + 264 separately served cells =
440 with one trial, or 1,320 with three; team total 1,320 / 3,960 respectively.
Those counts assume 24 programs and 11 arms. Model identities, program ordering,
trial count and manifest-based assignments still need the pilot/freeze; do not
use the screenshot as an execution-ready shard. Tier 1 has six arms and a smaller
corpus as specified in architecture section 2.

## Resume order when requested

1. Keep the completed CPU checkpoint: no rerun or Secrets attachment is needed
   for mock validation. See [generator scope](generator_tier1.md) and F-006/F-007
   for what passed and platform mistakes to avoid. A2 is verified with a mock;
   the real-model walking skeleton is still required.
2. Track H/C: the real sandbox/tool boundary now exists and passed local Linux
   S4 (see [sandbox guide](sandbox.md) and F-008). Kaggle reached S4 but failed
   before tool execution (F-009). The diagnostic rerun confirmed namespace
   permission denial for the unprivileged probe (F-010). Keep the gate closed;
   validate another supported isolation backend/runtime before real agents.
   Complete the advanced analysis-tool bundle, runner integration, profile/hash
   provenance and launch gates. The mock runner still uses its scripted tools.
   Do not treat local Docker validation as Kaggle isolation evidence.
3. Add open-weight model profiles/adapters, serving/backend pins, model probes
   and the quota-aware real-run launch path. Choose actual model/provider IDs
   with Immad; none is selected. Hosted API Secrets are needed only for hosted
   requests, not for CPU validation. User-reported T4 access is not a serving
   probe. Follow section 6.14 before GPU or hosted launches.
4. Verify one real-model walking episode on Kaggle; build full synthetic-data
   analysis and operational checks (resume, sharding, budgets, retries/rate
   limits/fallbacks, snapshots and result integrity). Implemented components
   are described in section 4.1; the S1-S16 suite is not complete.
5. Run the Tier 0 pilot, calibrate difficulty/cue plausibility and cost, then
   freeze hypotheses, prompts, budgets, tools, model list and analysis plan.
   The SHA-256 algorithm-bait trap remains provisional (D-012). No performance
   estimate can be inferred from the scripted mock's 100% baseline.
6. Build/distribute the frozen corpus once, run Tier 1 with approved disjoint
   manifests, and analyze program-level deception penalties/intervals. Expand
   to the screenshot's Tier 2 allocation only after Tier 1 is complete enough
   to write up. Tier 2's extra arms, mixed-effects analysis and transcript
   coding, then paper/article/AgentRE-Bench deliverables remain future work.

This page is a continuation index, not permission to launch a run. New assistants
must verify current repository state and follow the linked current constraints.
