param([string]$Since)
# Compact live view of the pilot run: events, per-turn question/answer/result previews, episodes done. Closing it stops nothing.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$run=Join-Path $projectRoot 'data\pilot-harder\capability-v1\run'
if (-not $Since -and (Test-Path -LiteralPath (Join-Path $run 'PROCESS.json'))) { $Since=(Get-Content -LiteralPath (Join-Path $run 'PROCESS.json') -Raw | ConvertFrom-Json).launch_started }
$arguments=@('-B','-u',(Join-Path $projectRoot 'tools\route_screen\tier1_view.py'),'--dir',$run)
if ($Since) { $arguments+=@('--since',$Since) }
& (Join-Path $projectRoot '.venv\Scripts\python.exe') @arguments
