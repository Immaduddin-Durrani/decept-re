param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$homePath=Join-Path $projectRoot 'data\tier0-budget-calibration\v1'
$reviewPath=Join-Path $projectRoot 'data\tier0-budget-calibration\reviewed-apic-boot-v11\REVIEW.json'
$previous=Join-Path $homePath 'runs\8502466a78714105909a405440d6ea91'
$claim=Get-Content -LiteralPath (Join-Path $homePath 'CLEAN_ALLOWANCE.json') -Raw | ConvertFrom-Json
if ($claim.owner_output -ne $previous) {
    if ($claim.continuation_review -ne $reviewPath) { throw 'Allowance belongs to another continuation; review before starting.' }
    Write-Host "This continuation already owns the allowance ($($claim.status)); monitoring only, no replay."
    if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $claim.owner_output }
    else { Write-Host "Output: $($claim.owner_output)" }
    return
}
if ($claim.status -ne 'failed') { throw 'Only the reviewed failed APIC-boot owner may continue.' }
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'Another guest is active; preserve it.' }
if (-not (Test-Path -LiteralPath $reviewPath)) { throw 'Prepared review missing; preserve the existing allowance.' }
$review=Get-Content -LiteralPath $reviewPath -Raw | ConvertFrom-Json
if ($review.version -ne 'separate-tcg-cold-apic-retry-v1' -or $review.original_budget_reset -or $review.tier1_launch_authorized) { throw 'Wrong continuation review.' }
Write-Host 'Reviewed CLEAN continuation: retain all12 completed results (10solved,2valid unsolved); only48 remaining slots.'
Write-Host 'First runs zero-API full-state swap/isolation/private-score preflight: allow about5-20min, hard20min.'
Write-Host 'Exact early APIC kernel panic permits ONE cold retry within the SAME600s boot window; never retry a restore or post-readiness failure.'
Write-Host 'Same kernel flags, TCG, one live VM, prompts and model settings. All failed boot time remains charged.'
Write-Host 'Retains166 requests /1009821reported tokens /122880unknown-reserved tokens; no refunds or allowance reset.'
Write-Host ("120h campaign ceiling retained. Charged {0:N3}s including60s diagnostic reserve; remaining {1:N3}s." -f $review.prior_charged_s,($review.limits.seconds-$review.prior_charged_s))
Write-Host '48turns/180min/1.1Mtokens; tool600s; request300s; existing bounded provider retries and shared3s pacing (<40RPM).'
Write-Host '16GiB startup /10GiB per-case disk; critical memory and isolation/cleanup guards retained. Tier1 and Cues remain paused.'
New-Item -ItemType Directory -Force -Path (Join-Path $homePath 'runs') | Out-Null
$out=Join-Path (Join-Path $homePath 'runs') ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$runner=Join-Path $projectRoot 'tools\route_screen\budget_calibration_boot_runtime.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--phase','Clean','--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'RUNNER_ERROR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out;phase='Clean'} |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Reviewed continuation started, PID $($process.Id). Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $out }
