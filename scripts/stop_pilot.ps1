# Graceful stop: the episode in progress finishes and is saved, then the pilot halts. Nothing is killed or deleted.
$ErrorActionPreference='Stop'
$run=Join-Path ([IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))) 'data\pilot-harder\capability-v1\run'
New-Item -ItemType Directory -Force -Path $run | Out-Null
New-Item -ItemType File -Force -Path (Join-Path $run 'STOP_REQUESTED') | Out-Null
Write-Host 'Stop requested. The current episode will finish (typically 5-60 min, up to ~3.3 h); no new one starts.'
