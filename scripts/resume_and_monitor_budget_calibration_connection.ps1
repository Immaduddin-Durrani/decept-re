param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$homePath=Join-Path $projectRoot 'data\tier0-budget-calibration\v1'
$reviewPath=Join-Path $projectRoot 'data\tier0-budget-calibration\reviewed-connection-retry-v10\REVIEW.json'
$claim=Get-Content -LiteralPath (Join-Path $homePath 'CLEAN_ALLOWANCE.json') -Raw | ConvertFrom-Json
$previous=Join-Path $homePath 'runs\b7c5cf72ed0641edb8d5f932f4f53604'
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
if ($review.version -ne 'separate-tcg-tool600-connection-v1' -or $review.tier1_launch_authorized -or $review.original_budget_reset) { throw 'Wrong continuation review.' }
Write-Host 'Reviewed CLEAN connection continuation: preserve first solve; resume second episode at10completed turns after verified workspace recovery.'
Write-Host 'At most2 connection retries per turn, within existing4total retries; waits15/30/60/120s, max300s total backoff. Each request <=300s.'
Write-Host 'Retains34requests /93248reported /102400unknown-reserved tokens. No refund; failed sequence11 stays charged.'
Write-Host ("Campaign charged {0:N3}s including60s review reserve; remaining {1:N3}s." -f $review.prior_charged_s,($review.limits.seconds-$review.prior_charged_s))
Write-Host 'Reuses360artifacts,6serving checks and passed600s guest preflight. No repeated245s probes.'
Write-Host 'Fresh guest rebuilds only Ghidra workspace files; require identical saved output before API. Recovery time counts against remaining episode AND campaign allowances.'
Write-Host 'One live TCG VM; host/guest tools600s;48turns/180min/1.1Mtokens. Original episode usage retained; shared3s pacing remains below40RPM.'
Write-Host '16GiB startup /10GiB per-case disk checks and critical-memory/isolation guards retained. Tier1 and Cues stay paused.'
Write-Host 'No replay of completed model turns. Repeated invocation monitors only.'
New-Item -ItemType Directory -Force -Path (Join-Path $homePath 'runs') | Out-Null
$out=Join-Path (Join-Path $homePath 'runs') ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$runner=Join-Path $projectRoot 'tools\route_screen\budget_calibration_connection_runtime.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--phase','Clean','--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'RUNNER_ERROR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out;phase='Clean'} |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Reviewed continuation started, PID $($process.Id). Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $out }
