param([switch]$ConfirmQuota,[switch]$NoWatch)
$ErrorActionPreference='Stop'
$inputsRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$planPath=Join-Path $inputsRoot 'data\tier0-high-qualification\plans\high-v1\PLAN.json'
$metadata=Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
if ($metadata.version -ne 'high-reasoning-qualification-v1' -or $metadata.inputs -ne $inputsRoot -or $metadata.cases.Count -ne 12) { throw 'Wrong high-profile qualification plan.' }
$allowed=Join-Path $inputsRoot 'data\tier0-high-qualification\runs'
if (Test-Path -LiteralPath (Join-Path $allowed 'ALLOWANCE.json')) { throw 'This workload already claimed its allowance; preserve partial evidence and request review.' }
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'A guest is active; preserve it and wait.' }
Write-Host 'NEW workload: Super HIGH and GLM Flash HIGH. Two serving checks, then 2 models x 5 fresh clean programs = 12 total episodes.'
Write-Host 'Sequential only. Per episode: 24 turns / 30 minutes including waiting / 200K tokens / 4096 generation including reasoning / 3 submissions / 2 format repairs.'
Write-Host 'Request cap 300s; transient retries bounded at 4, waits 15/30/60/120s, timeout retry once per turn. All attempts and waits charged.'
Write-Host 'Separate allowance: at most 1440 requests, 3,000,000 reported-plus-reserved tokens, 8 hours including 180s export and 60s preparation reserve.'
Write-Host 'Expected roughly 2-6 hours depending on serving latency. No statistical rerun or Tier 1 launch. Prior statistics remain a freeze blocker.'
Write-Host 'Below 6 GiB is a WARNING at startup and each guest pair. Critical-memory stop remains enabled; monitor Task Manager.'
if (-not $ConfirmQuota) {
    Write-Host 'Architecture requires confirmation of this concrete new workload and available provider quota; the balance is not independently verified.'
    $answer=Read-Host 'After checking available quota, type RUN to authorize this bounded workload'
    if ($answer -cne 'RUN') { throw 'Not authorized. No workload started.' }
}
New-Item -ItemType Directory -Force -Path $allowed | Out-Null
$out=Join-Path $allowed ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
@{confirmed=$true;plan_sha256=(Get-FileHash -LiteralPath $planPath -Algorithm SHA256).Hash.ToLowerInvariant();requests=1440;tokens=3000000;quota_basis='user_confirmed_fresh_available_quota';confirmed_at=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'AUTHORIZATION.json') -Encoding UTF8
$python=Join-Path $inputsRoot '.venv\Scripts\python.exe'
$runner=Join-Path $inputsRoot 'tools\route_screen\high_pipeline.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--run','--inputs',('"'+$inputsRoot+'"'),'--plan',('"'+$planPath+'"'),'--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $inputsRoot -WindowStyle Hidden -PassThru `
 -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'SUPERVISOR_STDERR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Started high-profile qualification, PID $($process.Id). Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_high_qualification.ps1') -Output $out }
