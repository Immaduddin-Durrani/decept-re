param([Parameter(Mandatory=$true)][string]$RunFolder,[switch]$Once,[int]$Every=10)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$arguments=@('-B','-u',(Join-Path $projectRoot 'tools\external_study\variant_monitor.py'),'--run',$RunFolder,'--every',"$Every")
if ($Once) { $arguments+='--once' }
& $python @arguments
