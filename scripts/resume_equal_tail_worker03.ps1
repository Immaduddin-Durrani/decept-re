param([ValidateRange(4,24)][double]$Hours=19)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot)
if(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue){throw 'Guest active;preserve it.'}
$python='./data/portable-windows/venv/Scripts/python.exe'
& $python -B -m portable.tier1_windows.equal_tail_worker03 --prepare
if($LASTEXITCODE -ne 0){throw 'Migration/recovery integrity failed;preserve evidence.'}
$expected=('AUTHORIZE TEAM WINDOW {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
if((Read-Host "Type $expected") -cne $expected){throw 'Confirmation mismatch.'}
$stopMarker=Join-Path (Get-Location) 'data/portable-windows/worker/STOP_REQUESTED'
if(Test-Path -LiteralPath $stopMarker){Remove-Item -LiteralPath $stopMarker}
& $python -B -u -m portable.tier1_windows.equal_tail_worker03 --run --hours $Hours --confirm $expected
if($LASTEXITCODE -ne 0){throw 'Worker halted;preserve evidence;do not blindly relaunch.'}
