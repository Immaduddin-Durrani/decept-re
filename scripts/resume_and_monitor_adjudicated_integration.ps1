param([switch]$NoWatch)
$ErrorActionPreference = 'Stop'
$inputsRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$planPath = Join-Path $inputsRoot 'data\tier0-resolved-cues\plans\integration-headroom-continuation-v1\PLAN.json'
$metadata = Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
$python = Join-Path $inputsRoot '.venv\Scripts\python.exe'
$runner = Join-Path $inputsRoot 'tools\route_screen\adjudicated_resume.py'
$allowed = Join-Path $inputsRoot 'data\tier0-resolved-cues\integration\runs'
$vms = @(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue)
if ($vms.Count) { throw 'A guest is active; preserve it.' }
$out = Join-Path $allowed ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$arguments = @('-B','-u',('"'+$runner+'"'),'--run','--inputs',('"'+$inputsRoot+'"'),'--root',('"'+$metadata.code_root+'"'),'--plan',('"'+$planPath+'"'),'--output',('"'+$out+'"'))
$process = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $inputsRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'SUPERVISOR_STDERR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Reviewed continuation started, PID $($process.Id). Output: $out"
Write-Host "Original 10800-second cap retained; prior charge $($metadata.continuation.prior_charged_s) seconds includes 60-second diagnostic reserve."
Write-Host 'Close memory-heavy applications first. At least 6 GiB available physical RAM AND commit headroom required; extra margin helps.'
Write-Host '100 unattempted scripted cases; zero model/API calls. No allowance reset or automatic replay.'
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_resolved_cues.ps1') -Output $out }
