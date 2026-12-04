# Environment and reproducibility

## Offline analysis in this archive

Python 3.10+ and the standard library suffice for all six analysis commands in
`verify_support.py`. The current audit used CPython 3.12.15, 64-bit Windows,
and did not call a provider or launch a VM. The verification report records its
actual interpreter. `evidence/current-audit-environment.json` describes the
current collection PC only; it must not be substituted for a historical run's
hardware record. Rendering evidence text uses Pillow only during preparation;
neither Pillow nor image-rendering tools are needed to reproduce the numbers.

## Recorded experiment environment

The models were hosted NVIDIA endpoints:

- Muse: `meta/muse-glimmer-30b`
- Mistral: `mistralai/mistral-large-4-1t-a52b`
- Nemotron: `nvidia/nemotron-3.5-super-vl-120b-a12b`

These identifiers identify hosted configurations, not immutable provider weight
revisions or precision. Exact provider hardware and underlying model revisions
were not disclosed by the provider; no worker GPU is claimed as the inference
device. Current saved local Study 2 records identify runtime `local`, hardware
`windows-qemu-nim`, provider `nvidia`, serving `hosted` and model version
`unreported-hosted-alias`. Result/source hashes are in the lineage index.

The portable host requirements in `source/portable/tier1_windows/requirements.txt`
are pinned from the qualified Python 3.12 Windows environment. The broader
project requires Python >=3.11 (`source/pyproject.toml`) and has its own pinned
root requirements; these are different dependency scopes, not interchangeable
historical environment captures. Do not install or execute historical launch
tools merely to check saved analysis outputs.

The frozen tool guide records Ghidra 12.1.4, bash 5.2.37, ltrace 0.7.91,
radare2 6.2.4, strace 6.13 and xxd 9.1, and contains the historical Python token
`313`. That token is preserved as written; it is not silently converted into a
verified full Python version. Host QEMU setup documentation references 11.1.0;
its qualification receipts and binary hashes govern a particular host. Guest
configuration uses 4096 MiB RAM and a 2 GiB command-memory cap in the preserved
parent settings. A setup recommendation is not a measured host-memory value.

The common paper budget is 24 turns, 10800 wall seconds including model waiting
and retries, 1100000 cumulative tokens, 20480 context tokens, up to 8192
generated tokens including reasoning, three scored submissions and 600 seconds
per tool command, within remaining wall time. Provider profile omissions,
stream/retry policies, accounting reservations and continuation amendments are
recorded in frozen configuration and source bindings; use those exact files.
Old pilot diagnostics with changed limits must not be counted as new study
observations or mistaken for the final configuration.

Guest analysis and scoring use separate QEMU environments; local testing is not
a scored submission. Runtime saves, raw request/response/stream evidence,
qualification records and complete per-request accounting are retained privately.
The ZIP contains their safe hashes/reports, not their complete private bytes.
Historical per-worker CPU/RAM/OS/compiler details and external VM/tool assets
need the follow-up PC audits when not present in the published records. Exact
hosted API behavior is not guaranteed to be reproducible at a later date.

## Seeds and code history

Study 1 program seeds and families are in `supplement/program-inventory.csv`.
Study 2 program seeds, allocation and queue are in `supplement/guidance/frozen/`;
the fixed allocation, schedule and bootstrap seeds are documented in
`DATA_AND_PREPROCESSING.md`. No new randomness or experimental run is needed
for the packaged results. `SOURCE_COMMIT.json` and
`source/SOURCE_SNAPSHOT_MANIFEST.csv` identify the published source snapshot;
historical result-level source bindings remain separate.
