# Source code, history and provenance

Repository: https://github.com/Immaduddin-Durrani/decept-re

The repository supplies commit history; `SOURCE_COMMIT.json` identifies the
commit used by the archive builder and the packaged manuscript hash. The
included `source/` tree contains computational code, tests, portable Windows
worker, pinned requirements, generators/transforms, and selected operating
documentation. `source/SOURCE_SNAPSHOT_MANIFEST.csv` binds each packaged file
to its original repository path and hash, and records notebook-output removal.
This is a current source snapshot, not a claim that every file was the source
executed in every historical run. Historical run hashes/commits take priority
when reconstructing a specific execution.

Study 1 includes multiple execution/recovery source versions. The selected
result/report hashes and selection basis are in `evidence/study1-result-lineage.csv`;
the originating-host reports retain source bindings. Some helpers previously
existed only as local untracked files; the publication update adds those files
without changing their original bytes or treating them as newly executed.
Current helper bytes may differ from a historical sealed version, as shown by
the preserved binding, and are not a substitute for a missing older version.

Study 2's saved-report supplement is pinned to source commit
`5c92463f4fd04c5c1c0c57db8cc7b12a35bc8a66` in its provenance. Locally checked
execution records also retain their own recorded execution source commit
`081ded9d4867d8b387a77551f20b918ae28fbb99`. These identify different provenance
layers; do not overwrite either with the publication commit.

The two qualified source ZIPs under `source/portable/tier1_windows/` are retained
as source dependencies and indexed by hash. They are not the large VM images,
model weights, guest-state snapshots or tokenizer downloads needed for a new
run. Their entries are included in the package's credential-pattern review.
No historical instructions in included docs grant current launch permission.

The original private chat/attachment scan and evidence manifest are retained
outside the public archive; their hashes and coverage are published. Raw
scientific evidence remains private under the repository retention policy.
Sanitization applies only to publication derivatives and does not modify the
original evidence.
