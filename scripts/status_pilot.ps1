# Read-only: pilot episode counts and the per-tier report (no VM, no provider call).
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$tools=Join-Path $projectRoot 'tools\route_screen'
& $python '-B' (Join-Path $tools 'pilot_run.py') '--status'
& $python '-B' (Join-Path $tools 'pilot_report.py')
