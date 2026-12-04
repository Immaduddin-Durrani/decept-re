param([ValidateRange(4,24)][double]$Hours=19)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot)
if(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue){throw 'Guest active; preserve it.'}
& './data/portable-windows/venv/Scripts/python.exe' -B -m portable.tier1_windows.reviewed_request23 --prepare --reuse-verified-gates
if($LASTEXITCODE -ne 0){throw 'Recovery evidence differs; launch stopped.'}
$stopMarker=Join-Path (Get-Location) 'data/portable-windows/worker/STOP_REQUESTED'
if(Test-Path -LiteralPath $stopMarker){Remove-Item -LiteralPath $stopMarker}
& ./scripts/run_tier1_team_window.ps1 -Worker worker-03 -Hours $Hours -ReviewedRequest23 -ReuseVerifiedGates
