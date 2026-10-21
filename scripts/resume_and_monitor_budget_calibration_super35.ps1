param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$homePath=Join-Path $projectRoot 'data\tier0-budget-calibration\v1'
$reviewPath=Join-Path $projectRoot 'data\tier0-budget-calibration\reviewed-super35-v18\REVIEW.json'
$previous=Join-Path $homePath 'runs\c116d1d8768f4d478bc9386feeacc5d1'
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
& (Join-Path $PSScriptRoot 'prepare_and_monitor_budget_calibration_super35.ps1')
$review=Get-Content -LiteralPath $reviewPath -Raw | ConvertFrom-Json
if ($review.version -ne 'separate-super35-prospective-v1' -or $review.original_budget_reset -or $review.tier1_launch_authorized) { throw 'Wrong continuation review.' }
Write-Host 'Reviewed CLEAN continuation: preserve all38 original records; retain37 selected rows and archive the failed zero-turn404 attempt unchanged.'
Write-Host '23 slots remain. Failed cal-budget-008 starts first under Nemotron3.5. Only9 unfinished Super slots change model;11 completed old-Super records keep their identities.'
Write-Host 'User-approved untested assumption: carry old Super Tier0 calibration forward for3.5 planning. Exact model versions retained; family summaries require the assumption label. Tier1 launch remains unauthorized.'
Write-Host 'New3.5 uses its own pinned tokenizer and unchanged structured JSON/generation settings. Two serving checks run before any guest; other models reuse prior serving evidence.'
Write-Host '720s requests for all models; Step5 streaming, GLM/Super nonstreaming; all other task/tool/isolation settings and bounded retries unchanged.'
Write-Host 'Failed runtime restored:349.938s campaign and15.688s individual. Replacement starts with full10800s/48turns/1.1Mtokens; no extra allowance above the original individual cap.'
Write-Host 'Prior credits counted once. All514requests/3558431reported/430080unknown-reserved tokens stay charged; no request/token refunds. Diagnostics stay separate.'
Write-Host ("Charged {0:N3}s incl60s review reserve; remaining campaign {1:N3}s." -f $review.prior_charged_s,($review.limits.seconds-$review.prior_charged_s))
Write-Host 'Existing practical VM restore retry retained. No deliberate VM failure tests. Tier1/Cues stay paused.'
New-Item -ItemType Directory -Force -Path (Join-Path $homePath 'runs') | Out-Null
$out=Join-Path (Join-Path $homePath 'runs') ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$runner=Join-Path $projectRoot 'tools\route_screen\budget_calibration_super35_runtime.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--phase','Clean','--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'RUNNER_ERROR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out;phase='Clean'} |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Reviewed continuation started, PID $($process.Id). Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $out }
