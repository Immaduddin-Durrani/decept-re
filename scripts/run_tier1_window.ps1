param([Parameter(Mandatory=$true)][double]$Hours,[switch]$DryRun)
# Runs authorized Tier1 slices back to back for at most $Hours of wall-clock time (typically 5-6), then stops GRACEFULLY:
# the episode in progress finishes and is saved, no new one starts. Harmless failures are retried, big VM images are
# removed (recorded in PRUNE_MANIFEST.jsonl), and a report is written. Re-running continues from saved progress.
# Stop early at any time with:  scripts\stop_tier1_slice.ps1 -Slice <n>   (Ctrl+C closes only this window's viewer).
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$driver=Join-Path $projectRoot 'tools\route_screen\tier1_window.py'
if ($DryRun) { & $python -B $driver --hours $Hours --dry-run; return }
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'A guest is active; wait for it to stop first.' }
$expected=('AUTHORIZE WINDOW {0}H' -f ('{0:N2}' -f $Hours).Replace(',',''))
Write-Host "Window: up to $Hours h of real academic runs, slice after slice, until time runs out or something needs you."
Write-Host 'Typical: about 3.75 h per 10-episode slice; an episode may overrun the window by its own length (about 15-50 min).'
Write-Host "To confirm, type exactly:  $expected"
$typed=Read-Host 'Confirmation'
& $python -B -u $driver --hours $Hours --confirm $typed
