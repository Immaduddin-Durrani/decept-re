# One-time, typed, reviewed switch of the OPERATIONAL execution order: GLM and Nemotron assignments first
# (slices 1-60), Step5 assignments last (slices 61-90). Same 900 assignments, same IDs, no outcome dependence.
# Existing slice records, results, charges and evidence are kept; the old mixed slice is closed and its unused
# authorization is released, so you authorize slice 1 again afterwards. Refuses while a run is active.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'A guest is active; wait for the run to stop first.' }
Write-Host 'This changes only WHEN assignments run, not WHICH. It is a prospective operational decision (provider availability), not outcome-based.'
Write-Host 'Type exactly:  REORDER STEP5 LAST'
$typed=Read-Host 'Confirmation'
& (Join-Path $projectRoot '.venv\Scripts\python.exe') -B (Join-Path $projectRoot 'tools\route_screen\tier1_campaign_runtime.py') --migrate-order --confirm $typed
if ($LASTEXITCODE -ne 0) { throw 'Order was not changed.' }
