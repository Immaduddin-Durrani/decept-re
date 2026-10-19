$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$verifier = Join-Path $projectRoot 'tools\route_screen\tier1_freeze.py'
& $python -B $verifier --verify
if ($LASTEXITCODE -ne 0) { throw 'Freeze verification failed. Preserve artifacts and review the mismatch.' }
Write-Host 'Scientific configuration and pinned artifacts verified. Tier 1 remains unlaunched and requires fresh workload/quota authorization and preflight.'
