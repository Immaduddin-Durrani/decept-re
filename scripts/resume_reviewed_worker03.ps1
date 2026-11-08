param([ValidateRange(4,24)][double]$Hours=24)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot)
$python='.\data\portable-windows\venv\Scripts\python.exe'
if(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue){throw 'Guest active; preserve it.'}
& $python -B -m portable.tier1_windows.reviewed_deferred_stop
if($LASTEXITCODE -ne 0){throw 'Deferred recovery evidence differs; launch stopped.'}
& $python -B -m portable.tier1_windows.reviewed_force_stop --prepare --settle-pacing
if($LASTEXITCODE -ne 0){throw 'Recovery evidence differs; launch stopped.'}
$stopMarker=Join-Path (Get-Location) 'data/portable-windows/worker/STOP_REQUESTED'
if(Test-Path -LiteralPath $stopMarker){Remove-Item -LiteralPath $stopMarker}
& ./scripts/run_tier1_team_window.ps1 -Worker worker-03 -Hours $Hours -ReviewedForceStop -ReuseVerifiedGates
