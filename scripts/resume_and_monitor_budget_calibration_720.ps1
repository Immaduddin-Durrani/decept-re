param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$homePath=Join-Path $projectRoot 'data\tier0-budget-calibration\v1'
$reviewPath=Join-Path $projectRoot 'data\tier0-budget-calibration\reviewed-all-model720-v16\REVIEW.json'
$previous=Join-Path $homePath 'runs\24217f0224d045e19d54f8fb7646d224'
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
& (Join-Path $PSScriptRoot 'prepare_and_monitor_budget_calibration_720.ps1')
$review=Get-Content -LiteralPath $reviewPath -Raw | ConvertFrom-Json
if ($review.version -ne 'separate-all-model720-resume-v1' -or $review.original_budget_reset -or $review.tier1_launch_authorized) { throw 'Wrong continuation review.' }
Write-Host 'Reviewed CLEAN continuation: preserve all32 original records; retain31 selected rows, resume failed Step5 checkpoint after5turns, then28 untouched slots.'
Write-Host 'All four original timeout NAs retained separately. No completed model request or tool command replay; fresh guests with unchanged isolation.'
Write-Host 'All remaining Step5 uses streaming; other models keep existing transport. Reasoning is separate; final text alone can execute.'
Write-Host 'All three models:720s request timeout, bounded by remaining case/campaign time. Existing retry limits/backoff/3s pacing remain.'
Write-Host 'Infrastructure-failure time restored: additional1757.875s campaign and1030.985s case credit; actual elapsed history retained.'
Write-Host 'All prior time credits counted once. Valid solved/unsolved episodes still consume time. No request/token credit.'
Write-Host 'Campaign cap438709.297s; original14430request/67Mtoken ceilings unchanged. Episode48turns/1.1Mtokens, no extra format repairs.'
Write-Host 'Retains452requests/3217485reported/389120unknown-reserved tokens; reasoning365666 is a subset.'
Write-Host ("Charged {0:N3}s incl60s review reserve; remaining campaign {1:N3}s." -f $review.prior_charged_s,($review.limits.seconds-$review.prior_charged_s))
Write-Host 'Diagnostic answer/usage remain separate; resume actual checkpoint at API16,43turns/868295tokens remaining.'
Write-Host 'Reuses360artifacts and passed VM/tool/serving evidence. Per-case isolation/target/pristine scoring checks remain mandatory.'
Write-Host 'Tier1/Cues stay paused. No guarantee720s prevents future provider timeouts; another infrastructure stop requires review.'
New-Item -ItemType Directory -Force -Path (Join-Path $homePath 'runs') | Out-Null
$out=Join-Path (Join-Path $homePath 'runs') ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$runner=Join-Path $projectRoot 'tools\route_screen\budget_calibration_720_runtime.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--phase','Clean','--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'RUNNER_ERROR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out;phase='Clean'} |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Reviewed continuation started, PID $($process.Id). Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $out }
