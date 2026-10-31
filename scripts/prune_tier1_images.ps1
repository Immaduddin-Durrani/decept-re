# Removes big leftover VM disk images under data\tier1-campaign\calibrated-v3\runs (never evidence, logs or results).
# Each file's path, size and SHA-256 are recorded first in PRUNE_MANIFEST.jsonl. Refuses while a guest is active.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'A guest is active; wait for it to stop first.' }
Write-Host 'Type exactly:  PRUNE IMAGES'
$typed=Read-Host 'Confirmation'
& (Join-Path $projectRoot '.venv\Scripts\python.exe') -B (Join-Path $projectRoot 'tools\route_screen\tier1_window.py') --prune --confirm $typed
