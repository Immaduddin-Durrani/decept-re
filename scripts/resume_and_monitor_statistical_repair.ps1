param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$inputsRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$planPath=Join-Path $inputsRoot 'data\tier0-statistical-repair\plans\file-continuation-v1\PLAN.json'
$metadata=Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
$allowed=Join-Path $inputsRoot 'data\tier0-statistical-repair\runs'
if ($metadata.version -ne 'statistical-repair-v1' -or $metadata.inputs -ne $inputsRoot -or $metadata.settings.workers -ne 3 -or $metadata.continuation.original_budget_reset -ne $false) { throw 'Wrong reviewed statistics continuation.' }
if ((Get-FileHash -LiteralPath (Join-Path $allowed 'ALLOWANCE.json') -Algorithm SHA256).Hash.ToLowerInvariant() -ne $metadata.continuation.allowance_sha256) { throw 'Allowance changed; preserve results and obtain a new continuation review. No automatic replay/reset.' }
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'A guest is active; preserve it and finish that workload first.' }
$out=Join-Path $allowed ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$python=Join-Path $inputsRoot '.venv\Scripts\python.exe'
$runner=Join-Path $inputsRoot 'tools\route_screen\statistical_repair_resume.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--run','--inputs',('"'+$inputsRoot+'"'),'--plan',('"'+$planPath+'"'),'--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $inputsRoot -WindowStyle Hidden -PassThru `
 -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'STDERR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Reviewed statistics continuation started, PID $($process.Id). Output: $out"
Write-Host 'Reuses 321/486 complete cells unchanged: LOW 139, HIGH 120, proposed roster 62. Only 165 incomplete/unattempted cells remain.'
Write-Host 'Two interrupted cells had no saved aggregates/RNG state and restart from their original deterministic seeds; no complete cell is recomputed. Earlier runtime stays charged.'
Write-Host "Original 10800-second cap retained. Prior charge including 600-second review reserve: $($metadata.continuation.charged_s) seconds. No allowance reset."
Write-Host 'Three CPU workers, one numerical thread each, shared 1.5 GiB memory cap. Zero VMs and model/API calls. Original per-input time charges retained.'
Write-Host 'Progress is append-only; the watcher no longer competes with replacement of a live progress snapshot. Checkpoint writes use bounded sharing-violation retries.'
Write-Host 'Estimate 1-10 minutes based on the first attempt; conservative caps remain. Completion still requires inspection of coverage, power and sizing results.'
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_statistical_repair.ps1') -Output $out }
