param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$inputsRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$planPath=Join-Path $inputsRoot 'data\tier0-high-qualification\plans\remaining-clean-250k-v1\PLAN.json'
$metadata=Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
$allowed=Join-Path $inputsRoot 'data\tier0-high-qualification\runs'
if ($metadata.inputs -ne $inputsRoot -or $metadata.version -ne 'high-reasoning-qualification-v1' -or $metadata.cases.Count -ne 9) { throw 'Wrong reviewed continuation.' }
if ((Get-FileHash -LiteralPath (Join-Path $allowed 'ALLOWANCE.json') -Algorithm SHA256).Hash.ToLowerInvariant() -ne $metadata.continuation.allowance_sha256) { throw 'Allowance changed; preserve evidence and review. No replay authorized.' }
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'A guest is active; preserve it.' }
$out=Join-Path $allowed ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$authorization=Get-Content -LiteralPath (Join-Path $metadata.continuation.previous 'AUTHORIZATION.json') -Raw | ConvertFrom-Json
$authorization.plan_sha256=(Get-FileHash -LiteralPath $planPath -Algorithm SHA256).Hash.ToLowerInvariant()
$authorization | Add-Member -Force -NotePropertyName inherited_authorization -NotePropertyValue $true
$authorization | Add-Member -Force -NotePropertyName continuation_basis -NotePropertyValue 'User requested reviewed continuation; original quota authorization and cumulative limits retained, balance not rechecked.'
$authorization | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'AUTHORIZATION.json') -Encoding UTF8
$python=Join-Path $inputsRoot '.venv\Scripts\python.exe'
$runner=Join-Path $inputsRoot 'tools\route_screen\high_bounded_remaining_resume.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--run','--inputs',('"'+$inputsRoot+'"'),'--plan',('"'+$planPath+'"'),'--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $inputsRoot -WindowStyle Hidden -PassThru `
 -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'SUPERVISOR_STDERR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Reviewed remaining-clean continuation started, PID $($process.Id). Output: $out"
Write-Host "Original 28800-second cap retained; prior charge including review reserve: $($metadata.continuation.charged_s) seconds. No quota reset."
Write-Host 'Reuses six verified binaries and both unchanged base images with archive-recovered metadata. Redaction filename corruption fixed; all runtime checks retained.'
Write-Host 'Reuses both PASSED serving checks and preserves first unresolved clean row. Runs only nine unattempted clean episodes, sequential; no replay or budget reset.'
Write-Host 'Remaining nine clean cases: hard 250000-token ceiling including unknown-usage reserves; original stopped 200K episode unchanged. 24 turns / 30 minutes / original campaign caps retained.'
Write-Host 'Both models: 8192 generation incl reasoning; 20480 context preserves previous prompt capacity. Other episode and campaign caps unchanged. No automatic escalation.'
Write-Host 'API error usage reservation retained. Super eligibility remains incomplete unless the unresolved outcome is resolved separately; no invented failure or success.'
Write-Host 'Below 6 GiB warns and continues. Below 256 MiB physical OR commit headroom for five seconds still stops.'
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_high_qualification.ps1') -Output $out }
