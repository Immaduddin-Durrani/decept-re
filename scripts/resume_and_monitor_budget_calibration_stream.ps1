param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$homePath=Join-Path $projectRoot 'data\tier0-budget-calibration\v1'
$reviewPath=Join-Path $projectRoot 'data\tier0-budget-calibration\reviewed-step5-stream-v15\REVIEW.json'
$previous=Join-Path $homePath 'runs\674da5aa2e9b42b9bd2fa379b180de81'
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
if (-not (Test-Path -LiteralPath $reviewPath)) { throw 'Prepared review missing; preserve the existing allowance.' }
$review=Get-Content -LiteralPath $reviewPath -Raw | ConvertFrom-Json
if ($review.version -ne 'separate-step5-stream-resume-v1' -or $review.original_budget_reset -or $review.tier1_launch_authorized) { throw 'Wrong continuation review.' }
Write-Host 'Reviewed CLEAN continuation: preserve all32 original records; retain31 selected rows, resume failed Step5 checkpoint after5turns, then28 untouched slots.'
Write-Host 'All three original timeout NAs retained separately. No completed model request or tool command replay; fresh guests with unchanged isolation.'
Write-Host 'All remaining Step5 uses streaming; other models keep existing transport. Reasoning is separate; final text alone can execute.'
Write-Host 'Resumed Step5 only:360s requests, unchanged from previous continuation. Other episodes retain300s; existing bounded retries/3s pacing remain.'
Write-Host 'Infrastructure-failure time restored: additional3669.359s campaign and2659.501s case credit; actual elapsed history retained.'
Write-Host 'Prior1282.063s amendment counted once. Valid solved/unsolved episodes still consume time. No request/token credit.'
Write-Host 'Campaign cap436951.422s; original14430request/67Mtoken ceilings unchanged. Episode48turns/1.1Mtokens, no extra format repairs.'
Write-Host 'Retains450requests/3217485reported/348160unknown-reserved tokens; reasoning365666 is a subset.'
Write-Host ("Charged {0:N3}s incl60s review reserve; remaining campaign {1:N3}s." -f $review.prior_charged_s,($review.limits.seconds-$review.prior_charged_s))
Write-Host 'Diagnostic answer/usage remain separate; resume actual checkpoint at API14,43turns/909255tokens remaining.'
Write-Host 'Reuses360artifacts and passed VM/tool/serving evidence. Per-case isolation/target/pristine scoring checks remain mandatory.'
Write-Host 'Tier1/Cues stay paused. No guarantee360s prevents future provider timeouts; another infrastructure stop requires review.'
New-Item -ItemType Directory -Force -Path (Join-Path $homePath 'runs') | Out-Null
$out=Join-Path (Join-Path $homePath 'runs') ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$runner=Join-Path $projectRoot 'tools\route_screen\budget_calibration_stream_runtime.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--phase','Clean','--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'RUNNER_ERROR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out;phase='Clean'} |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Reviewed continuation started, PID $($process.Id). Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $out }
