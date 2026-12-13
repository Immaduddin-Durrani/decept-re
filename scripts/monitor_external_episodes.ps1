param([Parameter(Mandatory=$true)][ValidateSet('immad','hamza','rtx5080')][string]$Worker,[switch]$Once,[ValidateRange(2,3600)][int]$Every=2,[ValidateSet('events','dashboard')][string]$View='events')
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$arguments=@('-B','-u',(Join-Path $projectRoot 'tools\external_study\episode_monitor.py'),'--worker',$Worker,'--every',"$Every",'--view',$View)
if ($Once) { $arguments+='--once' }
& (Join-Path $projectRoot '.venv\Scripts\python.exe') @arguments
if ($LASTEXITCODE -ne 0) { throw 'Monitor failed; no execution state was changed.' }
