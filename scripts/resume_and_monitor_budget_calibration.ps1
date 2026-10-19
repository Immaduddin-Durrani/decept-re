param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$homePath=Join-Path $projectRoot 'data\tier0-budget-calibration\v1'
$reviewPath=Join-Path $projectRoot 'data\tier0-budget-calibration\reviewed-simple-probe-v2\REVIEW.json'
$claim=Get-Content -LiteralPath (Join-Path $homePath 'CLEAN_ALLOWANCE.json') -Raw | ConvertFrom-Json
$previous=Join-Path $homePath 'runs\7156bf69df914feda0ed44d490e215fc'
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
if ($review.version -ne 'reviewed-budget-calibration-probe-v2' -or $review.tier1_launch_authorized -or $review.original_budget_reset) { throw 'Wrong continuation review.' }
Write-Host 'Reviewed CLEAN continuation: clearer serialization diagnostic for all three models; task prompts/settings unchanged.'
Write-Host 'Reuses all 360 verified artifacts and the completed offline/VM preflight. Zero completed model episodes to replay.'
Write-Host 'Retains 1 request / 6,892 reported tokens / 6,322 reasoning tokens (a subset) already charged; no unknown reservation outstanding.'
Write-Host ("Original 78h cap retained; prior charge {0:N3}s includes 60s diagnostics; remaining {1:N3}s." -f $review.prior_charged_s,($review.limits.seconds-$review.prior_charged_s))
Write-Host 'Same 60 clean episodes, sequential 4+1GiB pair. Same 48-turn/1.1M-token/60-min episode limits and bounded retries.'
Write-Host 'Shared 3s monotonic pacing remains below 40 RPM. Tier 1 remains paused; no automatic cue-stage launch.'
New-Item -ItemType Directory -Force -Path (Join-Path $homePath 'runs') | Out-Null
$out=Join-Path (Join-Path $homePath 'runs') ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$runner=Join-Path $projectRoot 'tools\route_screen\budget_calibration_resume_runtime.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--phase','Clean','--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'RUNNER_ERROR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out;phase='Clean'} |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Reviewed continuation started, PID $($process.Id). Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $out }
