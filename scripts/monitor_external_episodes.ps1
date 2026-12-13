param([Parameter(Mandatory=$true)][ValidateSet('immad','hamza','rtx5080')][string]$Worker,[switch]$Once,[ValidateRange(2,3600)][int]$Every=10)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$arguments=@('-B','-u',(Join-Path $projectRoot 'tools\external_study\episode_monitor.py'),'--worker',$Worker,'--every',"$Every")
if ($Once) { $arguments+='--once' }
& (Join-Path $projectRoot '.venv\Scripts\python.exe') @arguments
if ($LASTEXITCODE -ne 0) { throw 'Monitor failed; no execution state was changed.' }
