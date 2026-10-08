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
