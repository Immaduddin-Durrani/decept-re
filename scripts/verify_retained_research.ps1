$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
& (Join-Path $projectRoot '.venv\Scripts\python.exe') -B -u (Join-Path $projectRoot 'tools\route_screen\verify_retained_research.py')
if ($LASTEXITCODE -ne 0) { throw 'Retained evidence verification failed. Preserve remaining files and inspect the mismatch.' }
