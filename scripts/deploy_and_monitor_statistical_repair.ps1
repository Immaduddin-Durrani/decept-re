param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$inputsRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$planPath=Join-Path $inputsRoot 'data\tier0-statistical-repair\plans\repair-v1\PLAN.json'
$metadata=Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
if ($metadata.version -ne 'statistical-repair-v1' -or $metadata.inputs -ne $inputsRoot) { throw 'Wrong statistical repair plan.' }
foreach ($property in $metadata.identities.PSObject.Properties) {
 $path=$property.Value.path
 if (-not (Test-Path -LiteralPath (Join-Path $path 'SUMMARY.json')) -or -not (Test-Path -LiteralPath (Join-Path $path 'SUPERVISOR_CLOCK.json'))) { throw 'The model run is not finished. Run this command after it exits; no statistics allowance claimed.' }
}
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'A guest is active. Finish the model workload first.' }
$allowed=Join-Path $inputsRoot 'data\tier0-statistical-repair\runs'
if (Test-Path -LiteralPath (Join-Path $allowed 'ALLOWANCE.json')) { throw 'Statistics allowance already claimed. Preserve evidence; no automatic replay or allowance reset.' }
New-Item -ItemType Directory -Force -Path $allowed | Out-Null
$out=Join-Path $allowed ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
Write-Host 'Three independent CPU workers: previous LOW evidence, measured Super/GLM HIGH evidence, and a separate assumed three-model roster sensitivity grid.'
Write-Host 'One numerical thread per worker; shared 1.5 GiB memory limit for the entire worker tree. Zero API calls and VM launches.'
Write-Host 'Hard cap 3h including 180s export and 60s diagnostics; each input at most 75min. No new provider quota required.'
Write-Host 'Expected roughly 15-90 minutes, unmeasured on the full grid. Critical-memory stop remains; no 6-GiB startup block.'
Write-Host 'Step5 has no current-settings measured outcomes; its transferred anchor is explicitly an assumption, not invented results.'
Write-Host 'Validates bounded KL and Hoeffding intervals on synthetic paired programs. It cannot derive real clue effects from clean-only data or guarantee a feasible study size.'
$python=Join-Path $inputsRoot '.venv\Scripts\python.exe'
$runner=Join-Path $inputsRoot 'tools\route_screen\statistical_repair.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--run','--inputs',('"'+$inputsRoot+'"'),'--plan',('"'+$planPath+'"'),'--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $inputsRoot -WindowStyle Hidden -PassThru `
 -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'STDERR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Started statistical repair PID $($process.Id). Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_statistical_repair.ps1') -Output $out }
