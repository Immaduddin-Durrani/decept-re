# Hamza project storage audit — 10 November 2026

User authorized an entire-root audit and deletion/replacement of unnecessary
large files. No study,VM,qualification,API probe or test suite was launched.
The study-supervisor lock was held during storage changes.

The metadata inventory covered 97,122files,with
0traversal errors and 0skipped links.
Initial logical size was 237.03GiB;unique allocated
file payload was 181.85GiB. Existing hardlinks
were counted once in that payload figure.

| Action | Result | Verified storage reduction |
|---|---|---:|
| Consolidate identical immutable backup VM images | 50historical paths now hardlink to byte-identical images;30redundant physical payloads removed | 68.81GiB |
| Lossless NTFS compression | 38unique historical VM images including pilot;all read-back SHA256 hashes unchanged | 40.39GiB |
| Delete regenerable Python bytecode | 1,912untracked,unreferenced cache files with retained Python source | 35.59MiB logical |

Verified duplicate/compression reduction is **109.19GiB**,
plus the small cache cleanup. The after-inventory measures
**72.64GiB unique allocated payload**;
audit outputs created during measurement account for a small difference.
C:free space at final verification was **180.47GiB**.
Drive-wide free space also changes independently of this project.

Folder properties can still show large logical sizes:hardlinks retain every
historical filename and transparent compression retains original logical lengths.
The file contents remain available directly at their existing paths.

## Evidence and reconstruction

No unique VM artifact was deleted or replaced by a hash-only stub. This is a
lossless storage optimization,not retirement of scientific evidence. Results,
transcripts,requests/responses/reasoning,checkpoints,submissions,accounting,
recovery plans,seals and qualification records remain intact. Every changed VM
payload was hashed before/after;only byte-identical copies with the same write
time were consolidated. Historical paths and SHA256 identities remain valid.
Backups now share storage;make an independent copy before opening an archived
image for writes. Existing and future active VM working images were not targeted.

All paused/deferred bundles,including the worker03-owned retained pause,were
excluded from consolidation/compression. One verified shared environment per
required role/version,task binaries,tokenizers,source/literature/PDFs,Python
environment,Git history and original offline release installers were retained.
The installers total about1.18GiB;remote release availability could not be
verified through the unauthenticated local GitHub CLI,so their offline copies
were kept. Source and dependencies remain available for later academic writing.
Only host bytecode with source present and no discovered integrity pin was
deleted;normal Python imports can regenerate it. No credentials were modified.

Final validation rechecked 138saved completed
result hashes (135current-owned plus3foreign),unchanged ledger/index,current
asset/source integrity and the exact-four foreign-retention seal including its
paused image hashes. Hamza remains135/135completed;ownership and primary-analysis
eligibility were not changed. Existing immutable manifests were not edited and
missing artifacts were not silently exempted. No source amendment or gate bypass
was introduced by this cleanup.

Detailed local inventory,hashes,allowlist,operation journal and verification:
`data/storage-audit/root-20261110T163324Z/`. These private audit files are excluded from Git.
