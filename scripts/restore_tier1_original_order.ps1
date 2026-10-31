# One-time, typed, reviewed switch of the OPERATIONAL execution order back to the ORIGINAL frozen manifest order
# (all three models mixed in every slice). Same 900 assignments, same IDs, no outcome dependence.
# The current (Step5-last) slice record, its charges and evidence are kept as legacy2-slice-001; its unused
# authorization is released, so you authorize slice 1 again afterwards. Refuses while a run is active.
# Step5 requests use BACKUP_NVIDIA_KEY (decision D-174) in either order.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'A guest is active; wait for the run to stop first.' }
Write-Host 'This changes only WHEN assignments run, not WHICH. It is a prospective operational decision (provider availability), not outcome-based.'
Write-Host 'Type exactly:  RESTORE ORIGINAL ORDER'
$typed=Read-Host 'Confirmation'
& (Join-Path $projectRoot '.venv\Scripts\python.exe') -B (Join-Path $projectRoot 'tools\route_screen\tier1_campaign_runtime.py') --migrate-order --confirm $typed
if ($LASTEXITCODE -ne 0) { throw 'Order was not changed.' }
