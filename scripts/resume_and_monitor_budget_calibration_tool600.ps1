param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$homePath=Join-Path $projectRoot 'data\tier0-budget-calibration\v1'
$reviewPath=Join-Path $projectRoot 'data\tier0-budget-calibration\reviewed-tcg-tool600-v9\REVIEW.json'
$claim=Get-Content -LiteralPath (Join-Path $homePath 'CLEAN_ALLOWANCE.json') -Raw | ConvertFrom-Json
$previous=Join-Path $homePath 'runs\2b5b34f8f8824440bdabb9fcf9f1e8b0'
if ($claim.owner_output -ne $previous) {
    if ($claim.continuation_review -ne $reviewPath) { throw 'Allowance moved to another owner; inspect before continuing.' }
    Write-Host "Reviewed continuation already owns this allowance ($($claim.status)). No replay or budget reset."
    if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $claim.owner_output }
    else { Write-Host "Saved output: $($claim.owner_output)" }
    return
}
if ($claim.status -ne 'failed') { throw 'This command covers only the reviewed failed diagnostic.' }
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'Another guest is active; preserve it and wait.' }
if (-not (Test-Path -LiteralPath $reviewPath)) { throw 'Prepared continuation review is missing; do not restart the original launcher.' }
$review=Get-Content -LiteralPath $reviewPath -Raw | ConvertFrom-Json
if ($review.version -ne 'separate-tcg-tool600-calibration-v1' -or $review.tier1_launch_authorized -or $review.original_budget_reset) { throw 'Wrong continuation review.' }
Write-Host '600s host AND guest tool cap for all3models; canonical bases unchanged, sealed tiny profile overlays applied at boot.'
Write-Host 'Reviewed TCG CLEAN continuation. Reuses passed snapshot/isolation/tool diagnostic (9min8s); no claim that intermittent Java instability is fixed.'
Write-Host 'Reviewed one-VM CLEAN continuation; same campaign ledger and remaining120h/67Mtoken/14430request ceilings.'
Write-Host 'TCG single-thread, boot600s per guest; one live QEMU only: park full analysis state to host-private disk, close it, score in pristine oracle, close oracle, restore analysis.'
Write-Host 'Reuses360 artifacts and6serving checks. Interrupted first attempt is preserved; user authorized distinct fresh episode with full episode allowance.'
Write-Host 'Retains14 requests /12270 reported /81920 unknown-reserved tokens. All earlier requests remain charged; no refund or campaign reset.'
Write-Host ("Cumulative charge {0:N3}s (incl60s review reserve); remaining {1:N3}s." -f $review.prior_charged_s,($review.limits.seconds-$review.prior_charged_s))
Write-Host 'Reuses prior TCG platform diagnostic and6serving checks. FIRST runs zero-API live600s-profile preflight, including245s command in EACH guest; allow about12-20min, hard30min. Every task still checks isolation/target/private scoring.'
Write-Host 'Requires16GiB free disk. Every episode retains48 turns/180min/1.1Mtokens; shared3s pacing, request/retry and critical-memory guards unchanged.'
Write-Host 'Tier1 and Cues remain paused. Repeated invocation monitors only; no automatic replay.'
New-Item -ItemType Directory -Force -Path (Join-Path $homePath 'runs') | Out-Null
$out=Join-Path (Join-Path $homePath 'runs') ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$runner=Join-Path $projectRoot 'tools\route_screen\budget_calibration_tool600_runtime.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--phase','Clean','--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'RUNNER_ERROR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out;phase='Clean'} |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Reviewed continuation started, PID $($process.Id). Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $out }
