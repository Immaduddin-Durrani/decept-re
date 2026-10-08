# Pilot recovery after the 8d51acd6e505 failure

The 2026-10-09 report review recovered the original Kaggle outputs locally at
`data/kaggle-pilot-results/8d51acd6e505/`. All 20 CPU integration checks and ten
S4 checks passed. Serving compilation and weight download completed in 1582.073
seconds. Both servers reported model loaded and a healthy listening endpoint.
No model probe or pilot episode ran.

The pinned backend maps library INFO messages to verbosity 4, while its default
is 3. Consequently, the offload verification regex had no layer-count message
to inspect. The new profile sets `--log-verbosity 4`; it still requires a
positive and complete layer count on each worker. Health is not GPU evidence.
`SERVER_STARTUP.json` records per-worker counts or health failures. Remote
offload, throughput and pilot outcomes remain unverified.

Source audit: pinned revision
`65840ed53c8653bfbf3e9014d9cbf71ac8c08725`, `common/log.cpp`
(`common_log_get_verbosity` and callback) and `common/arg.cpp` (verbosity option).
Copies are in ignored `data/serving-source-audit/`.

## What this failed run can recover

Reports, build logs, server logs and provenance are retained. The compiled
backend, weights and guest image were temporary and were not exported. They
are absent from the downloaded outputs. No episode results exist. This means
the first corrected attempt still needs a rebuild/download; the old 1900-second
setup cannot honestly be claimed as resumable. Its completed validation evidence
is preserved, but isolation must be tested again on a fresh runtime.

## Durable serving artifacts for subsequent attempts

The trusted supervisor now saves `recovery/backend.zip` and
`recovery/BACKEND_READY.json` immediately after compilation, before downloading
weights or starting models. The archive contains only the server and its shared
libraries, with per-file hashes and a compatibility identity. Downloaded public
pinned weights go directly to `recovery/<weights_file>` through a `.partial`
file. A completed checksum-verified download is renamed and receives
`WEIGHTS_READY.json`. Failed downloads remove their partial file.

The recovery directory is a separate Kaggle output, excluded from
`pilot-results.zip` to avoid duplicating approximately 4.7 GB of weights. It
contains no credentials, oracle data, generated sources or guest state, and is
never mounted inside an agent guest. These public weights are an explicit
exception to the original small-output rule. No extra Python dependency.

After a run exports a valid bundle, the next approved launch can attach that
kernel's outputs with `--reuse-kernel OWNER/SLUG --reuse-sha256 SHA256`, using
the archive hash from its downloaded `BACKEND_READY.json`. The launcher checks
the source syntax and metadata; the runtime finds that exact hash in Kaggle
input mounts. It checks archive bounds, paths, member hashes, backend revision,
build settings, architecture, libc and CUDA-toolkit version before writing
executables. A wrong, missing or incompatible bundle fails safely; it never
silently falls back to an expensive rebuild. Compatible cached weights must
match the original pinned size and hash. New output copies preserve the cache
for another continuation.

Compilation and download can be skipped with a compatible complete cache;
package installation, live CPU isolation, health/GPU checks and model probes
still run. An old passed S4 report never authorizes a different fresh machine.
Guest RAM, partial downloads, model-probe results and earlier episode identities
are not automatically resumed by this serving-cache feature. A changed serving
implementation changes experiment identity; old result rows are not silently
pooled. This failure has no episode results requiring migration.

No corrected GPU run is submitted by this recovery work. A later launch needs
fresh quota, budget approval, committed source and validated staging. Continue
to retrieve outputs only after the user reports completion; no monitoring.


## 2026-10-09: Reusable outputs now exist; JSON debug follows

e511dbc41376 passed 29/29 GPU layer checks on both workers, then failed its
format probes with missing outer JSON braces. No model episodes ran. Unlike
the preceding run, it exported recovery backend/weights with READY markers.
Approved backend SHA-256 is
`dac6249f36e13f874d1f2f2074193df43f282ba1b163d2b648f28004a07929cd`.
Attach this kernel's outputs for reuse; do not call a fresh public weight
download or CUDA compilation as a fallback if cache validation fails.

The shared adapter now requests schema-constrained JSON from the pinned
backend for every probe/episode. The versioned schema defines only 1-3
allowed calls with the exact required string arguments. Parser verification
remains strict, retaining raw text and refusing duplicate fields or truncated
JSON. Complete fences with LF/CRLF normalize delimiters only. Expanded probes
include submission format and a schema-conflicting prompt; no synthetic calls
are dispatched or oracle answers exposed. This changes experiment identity
and must be consistent across arms. Each additional model/backend still needs
its own compatibility probes; no universal model-success claim.

Fresh CPU isolation, full GPU offload and model probes must still pass. Reuse
skips compilation/Hugging Face download, but mounted-input copying, package
setup, hashing and fresh VM boots still cost time. The approved two-hour cap
is a maximum, not a target to consume; finish immediately when work completes.
