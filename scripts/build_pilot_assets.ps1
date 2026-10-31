param([switch]$DryRun)
# Builds the ten clean pilot programs as Linux ELF files inside the project's compiler VM (no model calls, Tier 1 untouched).
# -DryRun only checks the plan, sources and keys. You launch this; one compiler VM at a time; about 10-20 minutes.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$arguments=@('-B','-u',(Join-Path $projectRoot 'tools\route_screen\pilot_build.py'))
if ($DryRun) { $arguments+='--dry-run' }
& $python @arguments
if ($LASTEXITCODE -ne 0) { throw 'Pilot build did not finish; see data\pilot-harder\capability-v1\assets\ERROR.log' }
