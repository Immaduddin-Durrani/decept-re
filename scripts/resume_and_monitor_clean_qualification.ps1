param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$inputsRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$planPath=Join-Path $inputsRoot 'data\tier0-clean-qualification\plans\retry-amendment-v1\PLAN.json'
$metadata=Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
if ($metadata.inputs -ne $inputsRoot -or $metadata.cases.Count -ne 14 -or $metadata.transport_amendment.policy.request_timeout_seconds -ne 300) { throw 'Wrong continuation plan.' }
$allowed=Join-Path $inputsRoot 'data\tier0-clean-qualification\runs'
$allowance=Get-FileHash -LiteralPath (Join-Path $allowed 'ALLOWANCE.json') -Algorithm SHA256
if ($allowance.Hash.ToLowerInvariant() -ne $metadata.continuation.allowance_sha256) { throw 'Allowance changed; preserve evidence and review before another continuation.' }
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'A guest is active; preserve it.' }
$out=Join-Path $allowed ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$authorization=Get-Content -LiteralPath (Join-Path $metadata.continuation.previous 'AUTHORIZATION.json') -Raw | ConvertFrom-Json
$authorization.plan_sha256=(Get-FileHash -LiteralPath $planPath -Algorithm SHA256).Hash.ToLowerInvariant()
$authorization | Add-Member -NotePropertyName inherited_authorization -NotePropertyValue $true
$authorization | Add-Member -NotePropertyName amendment -NotePropertyValue 'User requested longer timeout and exponential retries; original quota caps retained, balance not rechecked.'
$authorization | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'AUTHORIZATION.json') -Encoding UTF8
$python=Join-Path $inputsRoot '.venv\Scripts\python.exe'
$runner=Join-Path $inputsRoot 'tools\route_screen\qualification_retry_pipeline.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--run','--inputs',('"'+$inputsRoot+'"'),'--plan',('"'+$planPath+'"'),'--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $inputsRoot -WindowStyle Hidden -PassThru `
 -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'SUPERVISOR_STDERR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Reviewed continuation started, PID $($process.Id). Output: $out"
Write-Host '300s request cap; up to 4 transient retries, waits 15/30/60/120s; timeout retry once. Retry-After honored when it fits.'
Write-Host 'Original 360-request / 3M-token / 7h30 caps retained, including prior spending and 60s review reserve.'
Write-Host 'GLM resumes 3 saved steps with only its original remaining episode time (about 52s); no fresh 600s episode.'
Write-Host 'One completed result retained; GLM continuation then 13 unattempted cases; statistics follows after guests close.'
Write-Host 'Requires 6 GiB available physical RAM AND commit headroom. Mixed transport policy remains a readiness review item.'
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_clean_qualification.ps1') -Output $out }
