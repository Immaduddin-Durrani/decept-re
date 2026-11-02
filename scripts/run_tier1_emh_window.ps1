param([ValidateRange(4,12)][double]$Hours=12,[switch]$Status)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$driver=Join-Path $projectRoot 'tools\route_screen\tier1_emh_run.py'
if ($Status) { & $python -B $driver --status; return }
$expected=('AUTHORIZE EMH WINDOW {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
Write-Host "New 30-program study: 900 fixed assignments, 24 turns per episode. Window: $Hours hours."
Write-Host 'One episode/VM lane. Caps: 5,000 API attempts and 40M reported + reserved tokens per window.'
Write-Host 'Reserves a complete episode before starting; may stop about 3.4 hours before the deadline.'
Write-Host 'Completed episodes are skipped on later windows. Any infrastructure interruption halts for review.'
Write-Host 'Stop gracefully: create data\tier1-campaign\emh30x1-v1\STOP_REQUESTED.'
$typed=Read-Host "Type $expected"
if ($typed -cne $expected) { throw 'Confirmation did not match; nothing launched.' }
& $python -B -u $driver --run --hours $Hours --confirm $typed
if ($LASTEXITCODE -ne 0) { throw 'Window stopped with an error; preserve evidence for review.' }
