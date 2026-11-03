$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
Write-Host 'Streaming/schema/tokenizer checks only: 12 sequential requests, both keys, three models; no VM or task episodes.'
& $python -B -u (Join-Path $projectRoot 'tools\route_screen\qualify_tier1_defer.py') --run
if ($LASTEXITCODE -ne 0) { throw 'Qualification failed; Tier 1 remains blocked. Preserve the receipts.' }
