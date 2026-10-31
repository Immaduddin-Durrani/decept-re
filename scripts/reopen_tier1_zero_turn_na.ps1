param([Parameter(Mandatory=$true)][string]$Episode,[string]$Note='zero-turn provider stall')
# Reviewed, typed reopening of an assignment that ended as an infrastructure NA with ZERO model answers
# (no response was ever saved). Its evidence and charges are archived, never deleted; it can run again later
# (at most 3 attempts in total). Anything with a saved model answer is refused.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'A guest is active; wait for the run to stop first.' }
Write-Host "Type exactly:  REOPEN $Episode"
$typed=Read-Host 'Confirmation'
& (Join-Path $projectRoot '.venv\Scripts\python.exe') -B (Join-Path $projectRoot 'tools\route_screen\tier1_campaign_runtime.py') --reopen-zero-turn --episode $Episode --note $Note --confirm $typed
if ($LASTEXITCODE -ne 0) { throw 'Episode was not reopened.' }
