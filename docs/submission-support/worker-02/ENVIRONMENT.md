# Recorded environment
The retained EXECUTION_BINDING.json and Study 2 HOST_BINDING.json record Windows-11-10.0.26300-SP0, AMD64, 16 logical CPUs and host Python 3.12.10. CPU model, installed RAM and local GPU identity were not independently established by these bindings. The current collection interpreter also reports Python 3.12.10. Matching version text does not establish an unchanged historical installation.

Both bindings identify QEMU 11.1.0 (v11.1.0-12130-ge470268ff4), SHA-256 47d57a6072e0bb3bd98f87926eb129eb1736dfe818c67b3b81ef7ce4edd0b3cd. The qualified runtime bundle is b9958f0462a42407e4f0878ed772eab23261959fff90ef919e0a9446fcca3214. These are recorded historical identities. This collection did not run QEMU, qualify a VM, or measure model-serving hardware.

The evaluated models used NVIDIA hosted endpoints. Requested IDs were meta/muse-glimmer-30b, mistralai/mistral-large-4-1t-a52b and nvidia/nemotron-3.5-super-vl-120b-a12b. The retained Nemotron qualification reported private/nvidia/nemotron-3.5-super-120b-a12b. Immutable provider weight revisions, serving precision and provider GPU hardware remain unreported. A local host label supplies no evidence of local model inference.

Pinned portable requirements and qualified-runtime metadata accompany historical-source/. Current source and tool versions are in the repository and paper/tier1-20261115/submission-support/ENVIRONMENT_AND_REPRODUCIBILITY.md. A requirements file describes a dependency scope and does not prove every package was measured on each historical run.

Study 1 program seeds 285101–285130 are in paper/tier1-20261115/supplement/program-inventory.csv. Study 2 allocation seed is 20261124, schedule seed 20261125, bootstrap seed 20261127 with 9,999 draws. Study 2 preserves program and trial bindings in its frozen records. Recorded budgets are 24 turns, 10,800 wall seconds, 1,100,000 cumulative tokens, 20,480 context tokens, 8,192 output tokens including reasoning and three scored submissions. Request waiting, unknown reservations and prior continuation accounting remain part of the recorded budgets.

Numerical verification uses the Python standard library. Archive reading used Node 24.15.0 zstd decoding. Publication text rendering uses the retained PyMuPDF 1.26.7 tool only during collection. No renderer or provider access is required for the numerical reproduction commands.
