$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$tool=Join-Path $projectRoot 'tools\route_screen\mistral_stream_probe.py'
& $python -B $tool --check
if ($LASTEXITCODE -ne 0) { throw 'Probe validation failed; nothing started.' }
Write-Host 'Replay one saved request with streaming, without executing its reply. Primary first; backup once on timeout only.'
Write-Host 'Deadlines: 180 s to first meaningful token, 60 s of inactivity, 540 s per attempt. Up to 20 min overall; at most two attempts.'
$phrase='AUTHORIZE MISTRAL STREAM TEST'
$typed=Read-Host "Type $phrase"
if ($typed -ne $phrase) { throw 'Confirmation did not match; nothing started.' }
& $python -B -u $tool --run --confirm $typed
if ($LASTEXITCODE -ne 0) { Write-Host 'Probe stopped without a passing response; evidence saved. Do not rerun automatically.' }
