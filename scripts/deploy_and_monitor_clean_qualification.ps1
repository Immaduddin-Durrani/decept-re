param([switch]$ConfirmQuota,[switch]$NoWatch)
$ErrorActionPreference='Stop'
$inputsRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$planPath=Join-Path $inputsRoot 'data\tier0-clean-qualification\plans\combined-v1\PLAN.json'
$metadata=Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
if ($metadata.version -ne 'clean-eligibility-and-statistics-v1' -or $metadata.inputs -ne $inputsRoot -or $metadata.cells.Count -ne 15) { throw 'Wrong qualification plan.' }
$allowed=Join-Path $inputsRoot 'data\tier0-clean-qualification\runs'
if (Test-Path -LiteralPath (Join-Path $allowed 'ALLOWANCE.json')) { throw 'This workload already claimed its allowance. Preserve partial evidence; continuation requires review.' }
$guests=@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue)
if ($guests.Count) { throw 'A guest is active; preserve it.' }
Write-Host 'New clean eligibility workload: 3 pinned profiles x 5 separate clean programs x 1 trial = 15 episodes.'
Write-Host 'API caps: 360 requests and 3,000,000 reported-plus-reserved tokens; no automatic retries or fallback.'
Write-Host 'Time caps: eligibility 6h; statistics 90min; combined 7h30 including export and 60s diagnostic reserve.'
Write-Host 'Zero main-study/Tier 1 calls. Existing ledgers and results remain preserved.'
if (-not $ConfirmQuota) {
    Write-Host 'Architecture requires fresh quota/workload authorization before model calls. Quota is user-confirmed, not independently verified.'
    $answer=Read-Host 'After checking fresh provider quota for those caps, type RUN to authorize this bounded workload'
    if ($answer -cne 'RUN') { throw 'Not authorized. No workload started.' }
}
$out=Join-Path $allowed ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$planHash=(Get-FileHash -LiteralPath $planPath -Algorithm SHA256).Hash.ToLowerInvariant()
@{confirmed=$true;plan_sha256=$planHash;requests=360;tokens=3000000;quota_basis='user_confirmed_fresh_available_quota';confirmed_at=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'AUTHORIZATION.json') -Encoding UTF8
$python=Join-Path $inputsRoot '.venv\Scripts\python.exe'
$runner=Join-Path $inputsRoot 'tools\route_screen\qualification_pipeline.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--run','--inputs',('"'+$inputsRoot+'"'),'--root',('"'+$metadata.code_root+'"'),'--plan',('"'+$planPath+'"'),'--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $inputsRoot -WindowStyle Hidden -PassThru `
 -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'SUPERVISOR_STDERR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Started combined qualification PID $($process.Id). Output: $out"
Write-Host 'At least 6 GiB available physical RAM AND commit headroom required; extra margin helps.'
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_clean_qualification.ps1') -Output $out }
