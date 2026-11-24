# Worker-03 second HTTP503 pause — 25 November 2026

**36/40completed:22solved,14unsolved;1paused and3untouched pending.** Latest completion5b255043e414e6a6(eval-emh-20 neutral/original trial2) ended unsolved at24turns.

The model API returned `content safety screening is temporarily unavailable` (HTTP503) on four bounded attempts. The runner saved both guests and a sealed checkpoint before stopping;cleanup passed. No local VM/code fault established;existing bounded deferral handling worked. No provider-code change, fresh-budget replacement or new experiment authorized by reporting.

| Episode | Program | Runtime/instructions | Trial | Status | Turns |
|---|---|---|---:|---|---:|
| `1a17593fbdcb1225` | eval-emh-03 | neutral/warning | 1 | solved | 15 |
| `4d0324fb1cc6b0e4` | eval-emh-03 | neutral/original | 1 | unsolved | 24 |
| `80d891fc1ee29785` | eval-emh-03 | misleading/warning | 1 | solved | 19 |
| `3e65582144427413` | eval-emh-03 | misleading/original | 1 | unsolved | 24 |
| `5e30b1ed3b8dfb3f` | eval-emh-20 | neutral/original | 1 | unsolved | 24 |
| `aee2d6ea6f914a10` | eval-emh-20 | misleading/warning | 1 | solved | 22 |
| `9989719b2ebfbfca` | eval-emh-20 | neutral/warning | 1 | solved | 14 |
| `8173f78172f4025b` | eval-emh-20 | misleading/original | 1 | solved | 21 |
| `dfdbc45679ba8f6d` | eval-emh-30 | misleading/original | 1 | unsolved | 24 |
| `21ffcfc1be90a1c3` | eval-emh-30 | neutral/original | 1 | solved | 21 |
| `3fcdd49910848492` | eval-emh-30 | neutral/warning | 1 | unsolved | 24 |
| `e48a66ce398ecb01` | eval-emh-30 | misleading/warning | 1 | solved | 13 |
| `e71d2c1b192dcce5` | eval-emh-02 | neutral/warning | 1 | unsolved | 24 |
| `2a7450e804053d87` | eval-emh-02 | misleading/warning | 1 | solved | 15 |
| `4b1f46687a3da2b1` | eval-emh-02 | misleading/original | 1 | solved | 6 |
| `27d00e3a2a266617` | eval-emh-02 | neutral/original | 1 | solved | 8 |
| `20a8ec81255e025b` | eval-emh-21 | neutral/warning | 1 | solved | 18 |
| `ebf95ae0f97b611d` | eval-emh-21 | misleading/warning | 1 | solved | 12 |
| `0cda83ef895d326a` | eval-emh-21 | misleading/original | 1 | solved | 11 |
| `006046b3fc1f4854` | eval-emh-21 | neutral/original | 1 | unsolved | 24 |
| `355d46b1cd608c5c` | eval-emh-30 | neutral/original | 2 | unsolved | 24 |
| `7b9caf1d31c207b2` | eval-emh-30 | misleading/warning | 2 | solved | 6 |
| `26ed5feffb51f8e3` | eval-emh-30 | neutral/warning | 2 | unsolved | 24 |
| `384db066c81fba60` | eval-emh-30 | misleading/original | 2 | solved | 11 |
| `ee4838a91bb2e17e` | eval-emh-21 | neutral/original | 2 | unsolved | 24 |
| `b5afdd1d1d38c115` | eval-emh-21 | misleading/warning | 2 | solved | 10 |
| `5f7e983f45582c16` | eval-emh-21 | misleading/original | 2 | solved | 7 |
| `4be4285fd8180d09` | eval-emh-21 | neutral/warning | 2 | solved | 9 |
| `7ccddec6c03bfa36` | eval-emh-02 | neutral/original | 2 | solved | 19 |
| `d04b9599ff8e1269` | eval-emh-02 | neutral/warning | 2 | solved | 22 |
| `9f7cc31cef9429f2` | eval-emh-02 | misleading/original | 2 | solved | 24 |
| `868dfda8fb4f432e` | eval-emh-02 | misleading/warning | 2 | solved | 8 |
| `fb665b10624c098f` | eval-emh-20 | misleading/original | 2 | unsolved | 24 |
| `de3f70d8cef3def8` | eval-emh-20 | neutral/warning | 2 | unsolved | 24 |
| `8c9bd4f2e8db0a23` | eval-emh-20 | misleading/warning | 2 | unsolved | 24 |
| `5b255043e414e6a6` | eval-emh-20 | neutral/original | 2 | unsolved | 24 |
| `60ed39d4dd8dee93` | eval-emh-03 | misleading/original | 2 | paused |  |
| `49d1362d66e6ac05` | eval-emh-03 | neutral/warning | 2 | pending |  |
| `8bf26ef951434550` | eval-emh-03 | misleading/warning | 2 | pending |  |
| `e80154b178f85fd5` | eval-emh-03 | neutral/original | 2 | pending |  |

Resume60ed39d4dd8dee93(eval-emh-03 misleading/original trial2) atturn11 with14turns left. Preserve19requests,64813input+23474outputtokens,184320unknown reserve and1571.344000000001prior seconds. Both VMstates/receipt hashes verified;saved-state continuation available. Retained qualification and frozen bindings rechecked offline. Provider recovery not tested. No VM/API/study launch or evidence deletion.

Launch:

```powershell
Set-Location 'D:\Decept re\decept-re'
.\data\portable-windows\venv\Scripts\python.exe -B -u -m portable.tier1_windows.guidance80_resume --worker worker-03 --run --hours 24 --confirm 'AUTHORIZE NEMOTRON80 worker-03 24.00H'
```

Monitor:

```powershell
Set-Location 'D:\Decept re\decept-re'
.\scripts\monitor_guidance80.ps1 -Worker worker-03
```
