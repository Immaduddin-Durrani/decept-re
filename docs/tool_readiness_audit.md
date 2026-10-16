Tool readiness audit — 16 October 2026

Scope: architecture sections2.1–2.3,5.3–5.5,8.3–8.10,11.4,18.4 and P7–P9.
Read-only inspection of existing source and completed evidence. No new VM,
model request, installation, benchmark, process inspection or run-status poll.
No active source/config/image/evidence/budget was changed. This document is
outside the running amendment's frozen source/config inventory.

The study concerns five benign generated validator families on Linux x86-64.
Tier2 expands experimental conditions and analysis; it does not require every
reverse-engineering tool or arbitrary malware, packers, architectures or targets.
"Very hard" currently has no separately validated readiness gate. It cannot be
claimed from package installation or the five short length6/round1 fixtures.

Current evidence and concrete gaps

| Capability | Evidence already present | Missing validation / next action |
|---|---|---|
| Static inspection | GNU tools; radare2 version and rabin2 metadata check | Recover expected functions, branches, constants and data on dedicated harder calibration fixtures; test actual radare2 analysis/r2pipe operations rather than metadata alone. |
| Ghidra | Real full C output twice on a calibration ELF, completion footer and clean return | Repeat on representative larger/multi-round optimized fixtures; verify target-function coverage and usable bounded output, not just presence of a footer. |
| GDB | Python prints42; starti and instruction at program counter succeed | Break at validator locations in stripped PIE, inspect registers/memory, step a validation branch, and recover a known fixture fact. |
| ltrace / strace | Current rich gate runs version commands and xxd | Trace a real dedicated validator, verify expected events/results, and verify process cleanup under restrictions. Version success does not prove tracing works on target. |
| angr / Z3 | Imports and trivial integer x==3 solve | ELF load/lifting, symbolic argv, bounded path exploration, extract a candidate and validate it with the private oracle. Distinguish unsupported instruction, timeout and unsolved constraint. |
| Capstone / Unicorn / Keystone / r2pipe / ELF parsing | Imports in current gate | Small known instruction decoding, assembly and emulation round trips; actual r2pipe command and ELF-section read. Check tool output against independent expected fixture facts. |
| Scripted solving / crypto | Python and packages in manifest | Run bounded concrete algorithms needed by the five template families; verify bytes, endianness and solver results. Native compilation is not an architectural requirement; if a later workflow needs it, first verify availability and justification. Trusted compiler preparation is not proof of compiler availability inside the agent sandbox. |
| Signatures / algorithm identification | Saved runtime path inventory only | No findcrypt/signsrch paths; YARA matches are scripts/docs/lexer, capa matches are unrelated names. No working scanner/database/plugin is established. Test existing recognition behavior if relevant; research a specific tool only if a predeclared task requires a missing capability. None is mandated by architecture. |
| Resource fit / failure reporting | Current limits and timeout/output controls exist; prior isolated S4 passed | Harder representative workloads within current memory/CPU/command/output limits; verify OOM/timeout classification and child cleanup. S4 explicitly notes no aggregate disk/cgroup quota and per-UID process-limit caveat. Assess their impact on selected platforms before expansion. |
| Tier2 static-only ablation | Basic sandbox policy tests exist | End-to-end actual study adapter must deny execution/interpreters/debuggers under static-only while preserving permitted static inspection; execution-enabled comparison must use its declared policy. No assumption that shell-based current execution route is already ablation-ready. |
| Tier2 honest / false-success conditions | Architecture plans these extensions | Full generator/schema/runner/oracle integration; unchanged accepted-input semantics, reliable true private oracle despite misleading output; all-arm exposure and result-accounting validation. More tools do not replace these tests. |
| Deployment portability | Local Windows/WHPX successes; older platform-specific reports | Validate the exact final Kaggle/T4/RTX3090 route selected, with actual image, model adapter, ELF, oracle and resource settings. One local host's success does not validate another platform; preserve prior TCG/Java failures. |

Evidence inspected

- src/decept_re/kaggle/scaffold_context.py::validate_rich_tools
- src/decept_re/kaggle/local_linux.py::validate_local_tools
- src/decept_re/kaggle/vm_s4_probe.py::GDB_PROBE_COMMAND
- src/decept_re/kaggle/paper_prepare.py (offline bundle and original tool gate)
- src/decept_re/kaggle/paper_protocol.py (bounded shell protocol/tool guide)
- data/nim-local-linux/reference-repeat-v1/cal-repeat-001/TOOLS_VALIDATION.json
- data/nim-local-linux/reference-repeat-v1/cal-repeat-001/RICH_TOOLS_VALIDATION.json
- data/nim-local-linux/reference-repeat-v1/cal-repeat-001/S4_VM.json
- data/nim-local-linux/paper-rich-v3/assets/VM_READY.json
- data/nim-local-linux/cue-materials-v1/attempt-003/TOOL_INVENTORY_AUDIT_PRIVATE.json
- tests/test_sandbox.py (policy/unit-test evidence, not later-tier full-route proof)

Recommended order after the current run

1. Predeclare a small dedicated technical calibration suite spanning the five
   templates and harder length/round/optimization cases, separate from eventual
   capability/evaluation seeds. Use known independent assertions/private oracle
   to check tools. Do not tune on confirmatory outcomes or promise every fixture
   is agent-solvable. Offline deterministic checks first; no model calls needed
   to establish basic functional tool behavior.
2. Run on an isolated copied/versioned environment after the active job ends,
   with an explicit separate technical-test budget. Do not charge these tests
   against, expand, or reset the active four-case campaign budget.
3. Record each tool's actual results, versions, bytes and timing/resource use.
   A package import or version command alone is insufficient for advanced use.
   Freeze a uniform tool policy across study arms; optional additions require
   pins/licensing/dependencies and a new reviewed image identity. Existing cue
   ratings concern fixed shown views; don't assume validity for changed views.
4. If a test establishes a missing capability, do focused official-documentation
   research before selecting a minimal addition. Revalidate isolation and live
   exposure afterward. Do not install a broad tool collection by default.
5. Validate the final hosting route and Tier2 static/execution/false-success
   conditions separately before claiming readiness. Independent eligibility,
   blinded ratings, analysis validation and study freeze also remain required.

Conclusion: principally local functional and bounded end-to-end testing, with
small targeted research only for a demonstrated missing capability. No heavy
technical test or research-based tool selection has been performed by this audit.
