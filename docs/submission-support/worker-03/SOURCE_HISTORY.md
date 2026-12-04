# Source history and bindings

Current main baseline is `aaca757d05637396ff75174b3c1469fe33a185ff`. Repository https://github.com/Immaduddin-Durrani/decept-re. REPOSITORY_FILE_REFERENCES.csv records exact current-checkout file hashes for source, configuration, outcomes and results. Git's text line-ending conversion can make checkout hashes differ from blob hashes. SOURCE_BINDINGS.csv records exact historical host snapshot hashes separately.

The original runtime checkout records commit e2f07b43021f1c690b8c90b37756d6a0035f685f with local modifications. Study 2 report provenance cites reporting commit 5c92463f4fd04c5c1c0c57db8cc7b12a35bc8a66. Local runtime HEAD alone does not bind modified source. Retained SOURCE_PROVENANCE.json execution hashes remain authoritative recorded bindings, with current-original verification status distinct from reported hashes.

The previously unpublished guidance80_interrupt_recovery.py is added under portable/tier1_windows. Its imports resolve to the existing guidance80, shutdown2 recovery, pause, stream and runtime modules. Offline publication checks parse its source without invoking recovery preparation or execution.

Historical-source contains exact host copies of Tier 1 selection/adjudication helpers, Study 2 export preparation, and runtime modules whose historical bytes differ from current main. These snapshots require their original relative layout, frozen private inputs, and historical runtime context. They write derived audit records when executed, so archive inspection and the public reproduction entry points are the supported verification route for this packet. The request23 launcher snapshot depends on its matched historical run_tier1_team_window.ps1. Current main has a different launcher interface. Both versions are identified by hashes. Required shared dependencies already on main include portable/tier1_windows, src/decept_re, tools/route_screen/statistical_repair_math.py and the retained configuration records.

Run from paper/tier1-20261115 using Python 3.10 or newer, with a new output directory outside protected evidence roots.

- python -B reproduce.py --outcomes supplement/episode-outcomes.csv --out <output>
- python -B reproduce_guidance.py --out <output>
- python -B reproduce_behavior.py --out <output>
- python -B reproduce_post_test.py --out <output>

All four passed during this audit. Global outcome exports and frozen configurations already exist on main and are referenced instead of overwritten. The newer manuscript on main takes precedence over the older local manuscript. Other local source differences remain in the historical checkout and are catalogued privately. No raw historical run output, accepted candidate, credential, paper download, installer, model weight or VM image belongs in this contribution.

Packet-local .gitattributes preserves exact evidence and historical-source bytes through Git checkout. Historical source whitespace is retained. FILE_MANIFEST.csv covers all packet files except itself.
