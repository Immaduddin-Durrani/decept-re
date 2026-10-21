param()
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$test=Join-Path $projectRoot 'tools\route_screen\test_post60_format.py'
$plan=Join-Path $projectRoot 'tools\route_screen\post60_format_plan.py'
Write-Host 'Offline preparation: mocked checks and sealing five diagnostic cases. No API or VM launch.'
$testTemp=Join-Path $projectRoot ('data\local-unit-checks\post60-format-'+[guid]::NewGuid().ToString('N'))
& $python -B -m pytest -q -p no:cacheprovider --basetemp $testTemp $test
if ($LASTEXITCODE -ne 0) { throw 'Offline checks failed; diagnostics stay paused.' }
& $python -B -u $plan
if ($LASTEXITCODE -ne 0) { throw 'Diagnostic preparation failed; do not launch.' }
Write-Host 'Preparation passed. Full historical integrity verification runs once after startup, with heartbeat and byte counts.'
