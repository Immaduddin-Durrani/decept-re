param([ValidateSet('Build','Clean','Cues')][string]$Phase='Build',[switch]$NoWatch)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$homePath=Join-Path $projectRoot 'data\tier0-budget-calibration\v1'
$claimPath=Join-Path $homePath ($Phase.ToUpperInvariant()+'_ALLOWANCE.json')
if (Test-Path -LiteralPath $claimPath) {
    $claim=Get-Content -LiteralPath $claimPath -Raw | ConvertFrom-Json
    Write-Host "This stage already claimed its allowance ($($claim.status)). Showing saved progress; no replay or budget reset."
    if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $claim.owner_output }
    else { Write-Host "Saved output: $($claim.owner_output)" }
    return
}
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) {
    throw 'A guest is active. Preserve it and wait before this sequential calibration.'
}
$bounds=@{
    Build=@{seconds=7200;max_requests=0;max_api_tokens=0;episodes=0}
    Clean=@{seconds=280800;max_requests=14430;max_api_tokens=67000000;episodes=60}
    Cues=@{seconds=554400;max_requests=28830;max_api_tokens=133000000;episodes=120}
}
Write-Host 'SEPARATE DIFFICULTY/BUDGET CALIBRATION. No Tier 1 launch or automatic setting adoption.'
Write-Host 'One VM pair at a time; below 6 GiB warns. Critical physical OR commit headroom below 256 MiB for 5s stops the owned worker tree.'
Write-Host 'Live stages: shared three-second gap AFTER every attempt, including retries and model switches; at most ~20 requests/minute from this runner.'
Write-Host 'Do not run another application against the same provider key during calibration.'
if ($Phase -eq 'Build') {
    Write-Host 'Build: verify frozen evidence/tests; compile 20 disjoint pilot programs and 360 artifact records, then one analysis/oracle preflight pair.'
    Write-Host 'ZERO API calls. Two-hour hard cap including 180s export and 60s diagnostics. Rough planning estimate 20-90 minutes, unmeasured.'
} else {
    $planPath=Join-Path $homePath 'PLAN.json'
    if (-not (Test-Path -LiteralPath $planPath)) { throw 'Run the offline Build stage first.' }
    $metadata=Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
    if ($metadata.version -ne 'separate-difficulty-budget-calibration-v1' -or $metadata.tier1_launch_authorized) { throw 'Wrong calibration plan.' }
    $buildClaim=Get-Content -LiteralPath (Join-Path $homePath 'BUILD_ALLOWANCE.json') -Raw | ConvertFrom-Json
    if ($buildClaim.status -ne 'completed') { throw 'Offline build/preflight has not passed.' }
    if ($Phase -eq 'Cues') {
        $cleanClaim=Get-Content -LiteralPath (Join-Path $homePath 'CLEAN_ALLOWANCE.json') -Raw | ConvertFrom-Json
        if ($cleanClaim.status -ne 'completed') { throw 'Complete/review the clean stage first. No automatic cue-stage launch.' }
    }
    Write-Host 'Episode maxima: 48 turns, 1,100,000 cumulative reported/reserved tokens, 60 min, 20,480 context, 8,192 generation including reasoning, 3 submissions, 2 repairs.'
    Write-Host '300s request cap; bounded waits 15/30/60/120s, at most four retries and one timeout retry per turn. Everything charged.'
    if ($Phase -eq 'Clean') {
        Write-Host 'CLEAN: 3 models x 4 structural presets x 5 templates x 1 trial = 60 episodes, plus six serialization probes.'
        Write-Host 'Separate hard ceilings: 67,000,000 reported-plus-reserved tokens; 14,430 attempts; 78 hours. These are worst-case allowances, NOT expected consumption.'
    } else {
        Write-Host 'CUES: 3 models x 5 predeclared pilot sentinels x 4 cues x 2 levels (misleading/neutral) x 1 trial = 120 episodes, plus six serialization probes.'
        Write-Host 'Reuses matched clean evidence. Separate ceilings: 133,000,000 tokens; 28,830 attempts; 154 hours. NOT expected consumption.'
    }
    Write-Host 'Provider basis is your supplied 40 RPM operating assumption; no verified unlimited daily allowance is claimed.'
    Write-Host 'Architecture section 6.14 requires fresh authorization of this concrete provider workload. This authorizes calibration only.'
    $required='CALIBRATE '+$Phase.ToUpperInvariant()
    $answer=Read-Host "Type $required to authorize only the displayed bounded stage"
    if ($answer -cne $required) { throw 'Not authorized. No API workload started.' }
}
New-Item -ItemType Directory -Force -Path (Join-Path $homePath 'runs') | Out-Null
$out=Join-Path (Join-Path $homePath 'runs') ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
if ($Phase -ne 'Build') {
    @{confirmed=$true;phase=$Phase;plan_sha256=(Get-FileHash -LiteralPath $planPath -Algorithm SHA256).Hash.ToLowerInvariant();
      limits=$bounds[$Phase];confirmed_at_utc=[DateTime]::UtcNow.ToString('o');provider_rpm_assumption=40;
      quota_basis='user_supplied_rate_assumption_and_explicit_bounded_stage_authorization';tier1_authorized=$false} |
      ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $out 'AUTHORIZATION.json') -Encoding UTF8
}
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$runner=Join-Path $projectRoot 'tools\route_screen\budget_calibration.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--phase',$Phase,'--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'RUNNER_ERROR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out;phase=$Phase} |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Started $Phase stage, PID $($process.Id). Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $out }
