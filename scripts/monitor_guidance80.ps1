param([ValidateSet('worker-01','worker-02','worker-03')][string]$Worker='worker-03', [switch]$Once)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot)
$python=Join-Path (Get-Location) 'data/portable-windows/venv/Scripts/python.exe'
if(!(Test-Path -LiteralPath $python)){$python=Join-Path (Get-Location) '.venv/Scripts/python.exe'}
$options=@('-B','-u','-m','portable.tier1_windows.guidance80_progress','--worker',$Worker,'--out',"data/studies/runtime-guidance80-nemotron-v3/$Worker/progress-export")
if(!$Once){$options+='--watch'}
& $python @options
if($LASTEXITCODE -ne 0){throw 'Progress monitor failed; study process is unaffected.'}
