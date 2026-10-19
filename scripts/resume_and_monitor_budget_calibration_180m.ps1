param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$homePath=Join-Path $projectRoot 'data\tier0-budget-calibration\v1'
$reviewPath=Join-Path $projectRoot 'data\tier0-budget-calibration\reviewed-episode-180m-v5\REVIEW.json'
$claim=Get-Content -LiteralPath (Join-Path $homePath 'CLEAN_ALLOWANCE.json') -Raw | ConvertFrom-Json
$previous=Join-Path $homePath 'runs\d3df5ace01f14b49ba29199708bea440'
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
if ($review.version -ne 'reviewed-budget-calibration-episode-180m-v5' -or $review.tier1_launch_authorized -or $review.original_budget_reset) { throw 'Wrong continuation review.' }
Write-Host 'Reviewed CLEAN continuation: all three models get 180-minute episodes; 48 turns, 1.1M tokens, generation8192, requests300s and retries unchanged.'
Write-Host 'Reuses all 360 artifacts and SIX passed serving checks. Interrupted VM setup had no task/API execution; old evidence remains intact.'
Write-Host 'Preserves10 requests / 8260 reported tokens / 61440 unknown-usage reserves. Shared3s pacing, sequential VM pairs.'
Write-Host ("Clean campaign cap120h (previous78h); prior charge {0:N3}s; remaining {1:N3}s. Token/request caps unchanged; completion not guaranteed." -f $review.prior_charged_s,($review.limits.seconds-$review.prior_charged_s))
Write-Host 'VM lifetime/CPU11700s; require11730s campaign headroom before a pair. Memory, isolation and cleanup guards retained.'
Write-Host 'No Tier1 launch, no Cues launch and no automatic budget reset.'
New-Item -ItemType Directory -Force -Path (Join-Path $homePath 'runs') | Out-Null
$out=Join-Path (Join-Path $homePath 'runs') ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$runner=Join-Path $projectRoot 'tools\route_screen\budget_calibration_180_runtime.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--phase','Clean','--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'RUNNER_ERROR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out;phase='Clean'} |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Reviewed continuation started, PID $($process.Id). Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $out }
