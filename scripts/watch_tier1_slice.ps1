param([Parameter(Mandatory=$true)][int]$Slice,[string]$Since)
# Compact live view: events, per-turn question/answer/result previews, remaining allowance. Closing it stops nothing.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$out=Join-Path $projectRoot ('data\tier1-campaign\calibrated-v3\runs\slice-{0:D3}' -f $Slice)
if (-not $Since -and (Test-Path -LiteralPath (Join-Path $out 'PROCESS.json'))) { $Since=(Get-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Raw | ConvertFrom-Json).launch_started }
$arguments=@('-B','-u',(Join-Path $projectRoot 'tools\route_screen\tier1_view.py'),'--slice',"$Slice")
if ($Since) { $arguments+=@('--since',$Since) }
& (Join-Path $projectRoot '.venv\Scripts\python.exe') @arguments
