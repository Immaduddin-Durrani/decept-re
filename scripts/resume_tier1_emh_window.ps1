param([ValidateRange(4,12)][double]$Hours=12)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$driver=Join-Path $projectRoot 'tools\route_screen\tier1_emh_resume.py'
& $python -B $driver --check
if($LASTEXITCODE -ne 0) { throw 'Recovery validation failed; nothing launched.' }
$expected=('RESUME MUSE THEN RUN {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
Write-Host 'Resume Muse at turn 7 of 24, using its saved conversation and decompilation file; old budgets remain charged.'
Write-Host "Keep completed Nemotron result, then continue remaining campaign assignments for up to $Hours hours."
Write-Host 'Fresh guest with restored saved file; this is not an exact RAM-state restore. Original NA evidence stays intact.'
$typed=(Read-Host "Type $expected").Trim().ToUpperInvariant()
if($typed -cne $expected) { throw 'Confirmation did not match; nothing launched.' }
& $python -B -u $driver --run --hours $Hours --confirm $expected
if($LASTEXITCODE -ne 0) { throw 'Recovery/window stopped; preserve evidence and do not repeat the one-shot command.' }
