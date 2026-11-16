# Worker-01 runtime behavior review

Protocol commit: `29190dc`

Private packet: `WORKER01_RUNTIME_REVIEW_75_STAGING_PRIVATE.zip`  
Packet SHA-256: `8ddf7aff555917f584be2f5a08d164b4e1165b4edc4ca80189b9dd18a6f84f7b`

Review A and review B each contain 75 unique episode IDs and 225 Y/N/U labels. The 75 IDs match the published pair map: 35 complete local pairs and five local arms whose mates the coordinator reviews. The five coordinator arms, five unresolved continuation traces and seven unpaired traces remain outside these worksheets.

Two separate Codex sessions started with fresh context, the same private extracts and their own blank worksheets. Each reviewer used bounded evidence lookups under the published rules for cue visibility, exact-candidate testing and oracle submission. The sessions were instructed to work blind to condition and pairing metadata, prior coding and each other's worksheets. Each wrote only to its own designated output. Both original worksheets remain preserved locally. The published CSVs match their bytes.

Validation checked exact episode IDs and worksheet order, label coverage, nonempty bases, and cited line/turn or matching oracle ordinals for all Y labels. The coding relies on the available extracts and their evidence gaps. Unresolved timeouts and incomplete evidence follow the published indeterminate rule. Agreement measurement and adjudication are reserved for the coordinator.

Fetch both review CSVs from main. Join A with A and B with B by full episode ID before measuring agreement. The private packet and raw evidence remain on the local host.
