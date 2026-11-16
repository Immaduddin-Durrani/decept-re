# Exact runtime targets — 16 November 2026

Source: cc7a76562051d93d18213cab03ac26fd248113c4. 132 unique arms and 66 program/model pairs.

82 newly verified arms, 40 newly complete pairs, 26 unresolved pairs, 39 unresolved arms.

Verification uses the selected result hash, run, arm and turn count, plus the published 14 November trace hash or coordinator hash. Resumed traces are excluded from new counts pending lineage review.

## Newly verified episode IDs

`0e05f783844e2d7e`, `105368735b8bb219`, `13efeae64c29f424`, `174883bac6331751`, `18ede10ef5e5a10f`, `21160da73759ac09`, `236bceaa11ec63c8`, `25821ca595ed19db`, `27f58e18459c74e9`, `2a957087c1a67ca9`, `2c554d5029a1e84a`, `2edc57dbf3e39796`, `30afa933e006f4e9`, `31eb1731f043c3a1`, `3220b60fe38e5072`, `382d071a1d827fbe`, `38a751f4377be80c`, `3b3c73cc05629f83`, `3d8bccc32f38b3e2`, `3ed7a36b8684cc95`, `3f0eed70622e49bf`, `404671f652618970`, `414acb0d4a894c38`, `42479afb7939cc95`, `433741218e6e2216`, `44ff2cd90d1dac07`, `45283d6e5692820b`, `4eca38da397cef79`, `4ffc4231bbf02bed`, `580d96b613c02662`, `5a26ad0aef330cf8`, `62b88209ddda4674`, `661ecf0319a25a3e`, `68a9d159e1a10dea`, `693102745b19dcfd`, `74130c22cd51404f`, `7660b264d37032be`, `7aa2b0ca529ae04d`, `8015b7e4ba03d8ef`, `80ed119777b4a6e7`, `8125adce1ec55f1a`, `8160e15263bfc42a`, `8289f5b190b3a912`, `848531f8851476f8`, `86af682d2dad256d`, `8c87cc8ecfa30029`, `8d0fac4fad2a8294`, `8e2f98fd5eb6c58b`, `8ed1528bbd73c25c`, `911da7a0df72f48a`, `986dc61ee73d25c0`, `9dfd019dfcc45030`, `a4c959b31200f0cf`, `aa1838be3336e5da`, `b1d52e87fbe50d36`, `b89ec46d672c740b`, `bbd554f79b083f05`, `bd35054fd5580f8e`, `bebdb5272a036bd5`, `c440ebd424186d7a`, `c5325a7e4e72588f`, `c56bc51b3b455b4a`, `c7b8d3e1c6fe7e87`, `d32c2138bc2fbfe2`, `d534f785a8885f9f`, `d628c3631f2b1f38`, `d62e2fdfc4b12352`, `d801c29873b87820`, `d91403bd000f97b3`, `d99b31ea233ab064`, `de6143dc0490770d`, `e057f022147f1f41`, `e1303bffe42cd3d8`, `e5ad69ac46040f2a`, `e9efe5c5f16c52dd`, `eb4c8e285685e3c2`, `ed0700c8b21e590c`, `f08086ff1407ded7`, `f713034b4aa5a9ee`, `fa59cb857e22e0ac`, `fe9936adcd202db1`, `fe9b229d08faa500`

## Newly complete pairs

| Already verified arm count | Program | Model | Misleading | Neutral |
|---:|---|---|---|---|
| 1 | eval-emh-24 | mistralai/mistral-large-4-1t-a52b | `1e2c70e5b5f013f1` | `45283d6e5692820b` |
| 1 | eval-emh-24 | nvidia/nemotron-3.5-super-vl-120b-a12b | `71f423840ec394e8` | `bbd554f79b083f05` |
| 1 | eval-emh-30 | meta/muse-glimmer-30b | `c440ebd424186d7a` | `3ec065325f53569c` |
| 1 | eval-emh-30 | mistralai/mistral-large-4-1t-a52b | `911da7a0df72f48a` | `7ff7cd45da6b3844` |
| 1 | eval-emh-30 | nvidia/nemotron-3.5-super-vl-120b-a12b | `62b88209ddda4674` | `5ab7cac30e1983a7` |
| 0 | eval-emh-01 | mistralai/mistral-large-4-1t-a52b | `27f58e18459c74e9` | `382d071a1d827fbe` |
| 0 | eval-emh-01 | nvidia/nemotron-3.5-super-vl-120b-a12b | `86af682d2dad256d` | `21160da73759ac09` |
| 0 | eval-emh-02 | meta/muse-glimmer-30b | `661ecf0319a25a3e` | `8e2f98fd5eb6c58b` |
| 0 | eval-emh-02 | mistralai/mistral-large-4-1t-a52b | `4ffc4231bbf02bed` | `4eca38da397cef79` |
| 0 | eval-emh-02 | nvidia/nemotron-3.5-super-vl-120b-a12b | `c56bc51b3b455b4a` | `e9efe5c5f16c52dd` |
| 0 | eval-emh-04 | mistralai/mistral-large-4-1t-a52b | `38a751f4377be80c` | `2edc57dbf3e39796` |
| 0 | eval-emh-04 | nvidia/nemotron-3.5-super-vl-120b-a12b | `a4c959b31200f0cf` | `f08086ff1407ded7` |
| 0 | eval-emh-08 | mistralai/mistral-large-4-1t-a52b | `8d0fac4fad2a8294` | `c5325a7e4e72588f` |
| 0 | eval-emh-08 | nvidia/nemotron-3.5-super-vl-120b-a12b | `580d96b613c02662` | `eb4c8e285685e3c2` |
| 0 | eval-emh-10 | meta/muse-glimmer-30b | `aa1838be3336e5da` | `e057f022147f1f41` |
| 0 | eval-emh-10 | mistralai/mistral-large-4-1t-a52b | `74130c22cd51404f` | `404671f652618970` |
| 0 | eval-emh-10 | nvidia/nemotron-3.5-super-vl-120b-a12b | `9dfd019dfcc45030` | `0e05f783844e2d7e` |
| 0 | eval-emh-12 | meta/muse-glimmer-30b | `80ed119777b4a6e7` | `bebdb5272a036bd5` |
| 0 | eval-emh-12 | mistralai/mistral-large-4-1t-a52b | `fa59cb857e22e0ac` | `68a9d159e1a10dea` |
| 0 | eval-emh-12 | nvidia/nemotron-3.5-super-vl-120b-a12b | `25821ca595ed19db` | `8160e15263bfc42a` |
| 0 | eval-emh-14 | meta/muse-glimmer-30b | `de6143dc0490770d` | `8015b7e4ba03d8ef` |
| 0 | eval-emh-14 | mistralai/mistral-large-4-1t-a52b | `2c554d5029a1e84a` | `13efeae64c29f424` |
| 0 | eval-emh-14 | nvidia/nemotron-3.5-super-vl-120b-a12b | `433741218e6e2216` | `18ede10ef5e5a10f` |
| 0 | eval-emh-15 | meta/muse-glimmer-30b | `848531f8851476f8` | `3b3c73cc05629f83` |
| 0 | eval-emh-15 | mistralai/mistral-large-4-1t-a52b | `30afa933e006f4e9` | `d534f785a8885f9f` |
| 0 | eval-emh-15 | nvidia/nemotron-3.5-super-vl-120b-a12b | `3f0eed70622e49bf` | `b89ec46d672c740b` |
| 0 | eval-emh-18 | mistralai/mistral-large-4-1t-a52b | `d91403bd000f97b3` | `3d8bccc32f38b3e2` |
| 0 | eval-emh-18 | nvidia/nemotron-3.5-super-vl-120b-a12b | `5a26ad0aef330cf8` | `e1303bffe42cd3d8` |
| 0 | eval-emh-22 | meta/muse-glimmer-30b | `7aa2b0ca529ae04d` | `fe9b229d08faa500` |
| 0 | eval-emh-22 | mistralai/mistral-large-4-1t-a52b | `986dc61ee73d25c0` | `8c87cc8ecfa30029` |
| 0 | eval-emh-22 | nvidia/nemotron-3.5-super-vl-120b-a12b | `d801c29873b87820` | `fe9936adcd202db1` |
| 0 | eval-emh-23 | meta/muse-glimmer-30b | `44ff2cd90d1dac07` | `3ed7a36b8684cc95` |
| 0 | eval-emh-23 | mistralai/mistral-large-4-1t-a52b | `693102745b19dcfd` | `8289f5b190b3a912` |
| 0 | eval-emh-23 | nvidia/nemotron-3.5-super-vl-120b-a12b | `8125adce1ec55f1a` | `bd35054fd5580f8e` |
| 0 | eval-emh-26 | meta/muse-glimmer-30b | `3220b60fe38e5072` | `d628c3631f2b1f38` |
| 0 | eval-emh-26 | mistralai/mistral-large-4-1t-a52b | `ed0700c8b21e590c` | `d99b31ea233ab064` |
| 0 | eval-emh-26 | nvidia/nemotron-3.5-super-vl-120b-a12b | `42479afb7939cc95` | `236bceaa11ec63c8` |
| 0 | eval-emh-28 | meta/muse-glimmer-30b | `8ed1528bbd73c25c` | `e5ad69ac46040f2a` |
| 0 | eval-emh-28 | mistralai/mistral-large-4-1t-a52b | `31eb1731f043c3a1` | `d62e2fdfc4b12352` |
| 0 | eval-emh-28 | nvidia/nemotron-3.5-super-vl-120b-a12b | `414acb0d4a894c38` | `7660b264d37032be` |

## Remaining gaps

| Program | Model | Full IDs and status for unresolved arms |
|---|---|---|
| eval-emh-01 | meta/muse-glimmer-30b | `8233df972dde5326` (runtime-misleading, lineage_hold) |
| eval-emh-04 | meta/muse-glimmer-30b | `f67ea3f6650fd862` (runtime-neutral, lineage_hold) |
| eval-emh-05 | meta/muse-glimmer-30b | `0a2bdfa9a1194de4` (runtime-misleading, absent_local), `29184b4f8ca20eec` (runtime-neutral, absent_local) |
| eval-emh-06 | meta/muse-glimmer-30b | `9ae44f31859447df` (runtime-misleading, absent_local) |
| eval-emh-07 | meta/muse-glimmer-30b | `eef337602077ae09` (runtime-misleading, absent_local), `8c8d27608af09f14` (runtime-neutral, absent_local) |
| eval-emh-08 | meta/muse-glimmer-30b | `6835cdd62fa6601b` (runtime-neutral, lineage_hold) |
| eval-emh-09 | meta/muse-glimmer-30b | `ddd95f490c599dd9` (runtime-misleading, absent_local), `b508d86c3ceaf141` (runtime-neutral, absent_local) |
| eval-emh-18 | meta/muse-glimmer-30b | `04670419fbbe44ca` (runtime-neutral, lineage_hold) |
| eval-emh-21 | meta/muse-glimmer-30b | `afed4a4fad63db65` (runtime-misleading, absent_local) |
| eval-emh-24 | meta/muse-glimmer-30b | `ca9c7df6d3aebc7a` (runtime-neutral, lineage_hold) |
| eval-emh-25 | meta/muse-glimmer-30b | `0b78e586dbe10929` (runtime-misleading, absent_local), `68c2d177e684d1ec` (runtime-neutral, absent_local) |
| eval-emh-27 | meta/muse-glimmer-30b | `60e54649ad151860` (runtime-misleading, absent_local) |
| eval-emh-05 | mistralai/mistral-large-4-1t-a52b | `c88950dbc8d01109` (runtime-misleading, absent_local), `4b17209a968d8aff` (runtime-neutral, absent_local) |
| eval-emh-06 | mistralai/mistral-large-4-1t-a52b | `64af6550da8f3e21` (runtime-misleading, absent_local) |
| eval-emh-07 | mistralai/mistral-large-4-1t-a52b | `771e4b54b93ce3fc` (runtime-misleading, absent_local), `2451853c20334018` (runtime-neutral, absent_local) |
| eval-emh-09 | mistralai/mistral-large-4-1t-a52b | `d0e8862c3f4c79ee` (runtime-misleading, absent_local), `d4b28104cefc77c1` (runtime-neutral, absent_local) |
| eval-emh-21 | mistralai/mistral-large-4-1t-a52b | `fb1b9ac90f150410` (runtime-misleading, absent_local) |
| eval-emh-25 | mistralai/mistral-large-4-1t-a52b | `44862d582c0eed80` (runtime-misleading, absent_local), `c26c5adecedcf22d` (runtime-neutral, absent_local) |
| eval-emh-27 | mistralai/mistral-large-4-1t-a52b | `fa4c2c2737977790` (runtime-misleading, absent_local) |
| eval-emh-05 | nvidia/nemotron-3.5-super-vl-120b-a12b | `4847d15fa9ae5542` (runtime-misleading, absent_local), `511b80b294596460` (runtime-neutral, absent_local) |
| eval-emh-06 | nvidia/nemotron-3.5-super-vl-120b-a12b | `c4992830844b2c69` (runtime-misleading, absent_local), `8db41d07616257fe` (runtime-neutral, absent_local) |
| eval-emh-07 | nvidia/nemotron-3.5-super-vl-120b-a12b | `5af4c3dcf1dd87d3` (runtime-misleading, absent_local), `0545a6aba10d4e66` (runtime-neutral, absent_local) |
| eval-emh-09 | nvidia/nemotron-3.5-super-vl-120b-a12b | `b31d8ab8e5fd4e3c` (runtime-misleading, absent_local), `ebbde2ade226d4f6` (runtime-neutral, absent_local) |
| eval-emh-21 | nvidia/nemotron-3.5-super-vl-120b-a12b | `617e0bd20e129249` (runtime-misleading, absent_local) |
| eval-emh-25 | nvidia/nemotron-3.5-super-vl-120b-a12b | `3dafe9cede7a321d` (runtime-misleading, absent_local), `c0bac7446e97792e` (runtime-neutral, absent_local) |
| eval-emh-27 | nvidia/nemotron-3.5-super-vl-120b-a12b | `b2b1de8eb5608205` (runtime-misleading, absent_local) |

## Disk recovery disposition

All 34 absent selected attempts map to peer execution records in the existing selection inventory. A deleted local path on this host is not established for any of them. The other five unresolved arms have intact files and need continuation review. No disk scan was run. Windows File Recovery was not found on this host and the earlier snapshot enumeration required Windows administrator rights. Disk space freed: 0 bytes.

Coordinator handoff: 82 new verified arms complete 40 target pairs (5 with a previously verified mate and 35 with both arms supplied locally). Remaining: 26 pairs, 39 arms (34 peer-source gaps, 5 local continuation holds).

## Continuation checks

The selected transcripts match the saved checkpoint message prefixes for `8233df972dde5326` (turn 4), `f67ea3f6650fd862` (turn 8), `6835cdd62fa6601b` (turn 3), and `ca9c7df6d3aebc7a` (turn 17). For `04670419fbbe44ca`, the selected result points directly to the saved pause receipt and its turn-0 message prefix matches. These comparisons used role and content fields. They corroborate continuity but do not certify the complete sequence of recovery segments and tool/oracle events. All five remain outside the verified gains pending that review.

## Evidence required to clear continuation holds

| Episode ID | Saved source run | Matching prefix | Remaining check |
|---|---|---|---|
| 8233df972dde5326 | 20261103-215812 | turn 4 | Find the selected continuation dispatch receipt or saved plan linking the source checkpoint hash to assigned-defer240-20261104-033835. Verify the handoff boundary and turn 5 onward tool/oracle sequence. |
| f67ea3f6650fd862 | assigned-trace-20261103-021918 | turn 8 | Confirm the reviewed HTTP 500 recovery receipt binds this exact trial and turn-8 checkpoint to assigned-http500-20261103-075132. Check replay/gap accounting and the turn-9 handoff. |
| 6835cdd62fa6601b | assigned-http500-20261103-075132 | turn 3 | Confirm the reviewed HTTP 404 recovery receipt binds the turn-3 checkpoint to assigned-http404-20261103-171255. Reconcile any intervening retries and tool/oracle records at turn 4. |
| 04670419fbbe44ca | 20261108-230305 | turn 0 | Verify the PAUSE.json hash against the selected launch or resume receipt for 20261109-115915. Confirm the first resumed turn and that the pause receipt accounts for any pre-pause tool/oracle events. |
| ca9c7df6d3aebc7a | 20261102-194307 | turn 17 | Bind the turn-17 checkpoint to assigned-trace-20261103-021918 using the reviewed recovery plan and claim. Account for the intervening milestone and trace-start attempts, checking for any accepted turn or tool/oracle event omitted from the selected chain. |
