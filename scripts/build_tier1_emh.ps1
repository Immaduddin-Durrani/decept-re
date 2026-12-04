param([ValidateRange(1,10)][int]$Batch=1,[switch]$All,[switch]$Check)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$tool=Join-Path $projectRoot 'tools\route_screen\tier1_emh_build.py'
$arguments=@('-B','-u',$tool)
if ($All) { $arguments+='--all'; $phrase='BUILD EMH ALL' } else { $arguments+=@('--batch',"$Batch"); $phrase="BUILD EMH $Batch" }
if ($Check) { $arguments+='--check' } else {
    Write-Host 'Build 30 evaluation programs, 300 selected ELFs. No model calls. One compiler VM at a time; up to 1 h per batch (10 batches with -All).'
    $typed=Read-Host "Type $phrase"
    if ($typed -ne $phrase) { throw 'Confirmation did not match; nothing started.' }
    $arguments+=@('--confirm',$typed)
}
& $python @arguments
if ($LASTEXITCODE -ne 0) { throw 'Build/check failed; preserve partial evidence for review.' }
