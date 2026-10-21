$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Write-Host 'Nemotron endpoint diagnostic only. Calibration stays paused; no VM launches.'
Write-Host 'One model-list lookup and one small completion; no retries. Separate diagnostic allowance; max256 generated tokens.'
Write-Host 'Same model and request options as the failed request; neutral prompt and reduced output cap. This is an availability check.'
Write-Host 'At most45s per lookup/request; progress every5s. Repeating this command does not resend requests.'
& (Join-Path $projectRoot '.venv\Scripts\python.exe') -B -u (Join-Path $PSScriptRoot 'diagnose_nemotron_endpoint.py')
if ($LASTEXITCODE -ne 0) { throw 'Diagnostic stopped. Preserve its output; calibration remains paused.' }
