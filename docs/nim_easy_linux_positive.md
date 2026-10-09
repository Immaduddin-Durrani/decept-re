NIM easy ELF Linux positive control, version 1 (2026-10-10)

Purpose: establish a real Linux positive control before a large comparison.
The local virtual test succeeded in all four reasoning-enabled Super attempts,
but disclosed the transformation through a virtual tool and did not execute an
ELF. This notebook asks Super to discover the transformation in an actual ELF.

The notebook uses the authenticated matrix bootstrap and shared NimClient,
strict parser, episode loop, checkpoints, tokenizer audits, QEMU/unprivileged
bubblewrap runtime and private oracle. The separate embedded configuration is
configs/nim_easy_positive.json. It does not replace the five-question matrix
configuration. Default APPROVE_RUN=False; no setup/inference starts until the
user enables NVIDIA_KEY and approves. CPU only, Internet enabled for setup/API,
guest offline, no web tools. No new dependencies.

Two offline Super profiles, low and high reasoning, independently attempt one
six-character, single-pass decode_compare binary in fresh guests. The new seed
and program ID are outside historical baselines. Compilation uses O0 to make
disassembly easier; the ELF remains stripped and leakage checked. The recorded
generator config declares O0 and schema defaults remain O2. This new diagnostic
cannot be pooled with historical O2 outcomes.

Before model tasks, existing hosted compatibility gates and genuine VM/tool
checks must pass. A separate guest then runs objdump and readelf on the actual
easy target. A bounded trusted procedure extracts XOR/add constants and rodata
bytes from those public outputs, derives alphanumeric candidates, tests them
inside the guest, and checks the single accepted candidate using the private
oracle. This procedure takes no generator source, seed or true-answer argument.
Its parsing supports this O0 decode fixture, not arbitrary reverse engineering.
Unsupported compiler output or an unsuccessful solve fails closed with reports;
model attempts do not start. Model guests boot fresh and never receive scripted
solver evidence, candidates or mutable state. The private source/oracle/key is
never copied to a guest.

Limits: 60 total API requests, 150000 reported API tokens, 30-minute scheduling
budget including a 3-minute reserve; 24 turns, 300 model-agent seconds, 49152
cumulative tokens and 16384 context per model attempt. Each generation permits
4096 tokens including up to 2048 reasoning tokens. No retries or fallback.
Use REQUESTS_AVAILABLE=60 as a chosen total run cap, not the displayed40RPM.
Serial API pacing respects that rate. Lower allowances may leave tasks pending.
Enable NVIDIA_KEY in this notebook's Add-ons → Secrets, Internet ON, Accelerator
None, then set APPROVE_RUN=True and run. Estimate15–30minutes, not a guarantee.

Outputs: nim-matrix-results.zip includes EASY_LINUX_POSITIVE_CONTROL.json,
public inspection evidence, both independent model results, exact public binary
hashes, model-visible request histories, token/admission/history-fitting audits,
tool results, full checkpoints and transcripts. Large recovery VM assets remain
outside the small ZIP. Download the ZIP after the user reports completion;
no agent polling/monitoring after deployment.

Interpretation: if scripted solving fails, investigate the environment or
supported solver procedure before interpreting model outcomes. If the scripted
solve passes and a model submits correctly, establish capability on this easy
ELF. If models fail, inspect traces for command misuse, lost evidence, budget
limits or reasoning errors. A failure alone does not prove model incapability;
a success alone does not establish general capability, deception eligibility,
memory benefit or the cause of previous baseline failures. Replicated tasks and
matched comparisons remain future work.

Current delivery: notebook created, 310 tests plus4subtests passed,2Linux-only
skips; existing Windows-incompatible sandbox tests excluded. Latest12focused
tests pass after clean-clone probe fallback. Ruff and release secret/frozen
section checks passed. Publication/deployment follows validation. Real
Linux procedure/model capability is unverified until a user-run report arrives.

Deployment accepted2026-10-10 from main1ed0df2: private CPU/InternetON,
inference disabled, no monitoring. URL:
https://www.kaggle.com/code/zalzalakhan/decept-re-nim-easy-linux-positive-control
Notebook 461260bytes, SHA256 6d909f0cc9508dd55ab5515461bdbd46fc93cb535d8fa8ee75fbb691bfccad05.
User live run and results review remain pending.

2026-10-10 v2 correction: first Kaggle user run stopped beforeVM, low
passed, high issued real binary inspections instead of demanded printfprobe.
Dedicated technical startup system context and explicit latest-user JSON
request remove that competing goal. Strictvalidation preserved; actualmodel
task prompts/isolation/scoring unchanged.49related tests and2live probe
checks passed (895reported tokens). New suite identity; redeployment follows.

V2 deployment accepted from mainbcdaec6: same privateCPU notebook, inference
disabled, no monitoring. Userrerun pending. Notebook463672bytes;
SHA256 b094d3e35df1a0df7057d9ade903e9d2df572a29e214fa98f654e532ab9c2a43.

V3 behavioral-probe correction, userauthorized2026-10-10: v2 stopped
after2requests/2732tokens because bothprofiles returned probe instead of
printfprobe. Valid command copying is now a separately recorded diagnostic:
actual/expected calls, exact match, classification and failure count are
saved in COMMAND_COPY_DIAGNOSTICS.json and SUMMARY. No probe calls execute or
are repaired. JSON/tool-contract/API/token/reasoning errors remain blocking;
scripted Linux solve must still pass. Five-question matrix stays strict. New
v3 identity prevents confusing prior blocked runs with new results.51focused
tests passed including full mocked progression despite wrongcopy commands.

Full release verification:314tests+4subtests passed,2Linux-only skips;
existing Windows-incompatible sandbox tests excluded. Ruff, secret scan and
frozen architecture section checks passed. LiveLinux/model results pending.

V3 deployment accepted from main5bbb7b4: same privateCPU Kaggle notebook,
inference disabled, no monitoring. Notebook466148bytes SHA256
ebdd0f46ae70345ea238d4a73970a7cee9a4f76e75d090a003d530078b7b55b0. User live results pending.

V4 real-output fix2026-10-10: v3 passed22Linuxchecks and bothtransport
gates (6calls2667tokens) but trustedpublicsolver regex recognized EAXxor
and missed actualALxor. No model attempt occurred. Supports bothforms, actual
guest-output regression passed. Bootstrap also replaces stalecompletedsummary
onfailure and preserves pendingepisodes.31relevanttests passed; actualmodel
ELFcapability still unmeasured. No source/answer hints or isolation changes.

V4 deployment accepted from main2f37c72: same privateCPU notebook, inference
disabled, no monitoring. SHA256 45f7f7cb8b3fa746027a750ac131ccf3d4dc5ce0f5fe3a722508b0c3c9459ee7.
Actual Linux/control/model results pending userrerun.
