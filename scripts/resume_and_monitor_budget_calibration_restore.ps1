param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$homePath=Join-Path $projectRoot 'data\tier0-budget-calibration\v1'
$reviewPath=Join-Path $projectRoot 'data\tier0-budget-calibration\reviewed-restore-retry-v17\REVIEW.json'
$previous=Join-Path $homePath 'runs\b7e501f90fd141838fbbb00fffb8c7e0'
$claim=Get-Content -LiteralPath (Join-Path $homePath 'CLEAN_ALLOWANCE.json') -Raw | ConvertFrom-Json
if ($claim.owner_output -ne $previous) {
    if ($claim.continuation_review -ne $reviewPath) { throw 'Allowance belongs to another continuation; review before starting.' }
    Write-Host "This continuation already owns the allowance ($($claim.status)); monitoring only, no replay."
    if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $claim.owner_output }
    else { Write-Host "Output: $($claim.owner_output)" }
    return
}
if ($claim.status -ne 'failed') { throw 'Only the reviewed failed timeout owner may continue.' }
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'Another guest is active; preserve it.' }
& (Join-Path $PSScriptRoot 'prepare_and_monitor_budget_calibration_restore.ps1')
$review=Get-Content -LiteralPath $reviewPath -Raw | ConvertFrom-Json
if ($review.version -ne 'separate-restore-handshake-retry-v1' -or $review.original_budget_reset -or $review.tier1_launch_authorized) { throw 'Wrong continuation review.' }
Write-Host 'Reviewed CLEAN continuation: preserve all33 selected records. GLM cal-budget-007 failed before its first model request; start it first, then26 other untouched slots.'
Write-Host 'All four original timeout NAs and failed GLM startup evidence retained. Completed episodes are never replayed.'
Write-Host 'All remaining Step5 uses streaming; other models keep existing transport. Reasoning is separate; final text alone can execute.'
Write-Host 'All three models:720s request timeout, bounded by remaining case/campaign time. Existing retry limits/backoff/3s pacing remain.'
Write-Host 'Failed startup/transition time restored:412.282s campaign credit; actual elapsed history retained.'
Write-Host 'Individual allowance remains the full10800s/48turns/1.1Mtokens: no model work had started, so no individual time was consumed. Prior credits counted once; no token/request refunds.'
Write-Host 'Campaign cap439121.579s; original14430request/67Mtoken ceilings unchanged. Episode48turns/1.1Mtokens, no extra format repairs.'
Write-Host 'Retains481requests/3460727reported/409600unknown-reserved tokens; reasoning365666 is a subset.'
Write-Host ("Charged {0:N3}s incl60s review reserve; remaining campaign {1:N3}s." -f $review.prior_charged_s,($review.limits.seconds-$review.prior_charged_s))
Write-Host 'Practical VM fix: one restart only before snapshot loading, after owned-process cleanup. No retries after loadvm/resume. No deliberate failure tests.'
Write-Host 'Reuses360artifacts and passed VM/tool/serving evidence. Per-case isolation/target/pristine scoring checks remain mandatory.'
Write-Host 'Tier1/Cues stay paused. No guarantee720s prevents future provider timeouts; another infrastructure stop requires review.'
New-Item -ItemType Directory -Force -Path (Join-Path $homePath 'runs') | Out-Null
$out=Join-Path (Join-Path $homePath 'runs') ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$runner=Join-Path $projectRoot 'tools\route_screen\budget_calibration_restore_runtime.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--phase','Clean','--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'RUNNER_ERROR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out;phase='Clean'} |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Reviewed continuation started, PID $($process.Id). Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $out }
