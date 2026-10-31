param([Parameter(Mandatory=$true)][string]$Episode,[Parameter(Mandatory=$true)][double]$Hours,
      [Parameter(Mandatory=$true)][int]$Requests,[Parameter(Mandatory=$true)][long]$Tokens,[string]$Note='reviewed')
# Records YOUR reviewed disposition of an interrupted assignment (kept as NA, never auto-replayed) and what to charge for it.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Write-Host "Type exactly:  REVIEWED $Episode"
$typed=Read-Host 'Confirmation'
& (Join-Path $projectRoot '.venv\Scripts\python.exe') -B (Join-Path $projectRoot 'tools\route_screen\tier1_campaign_runtime.py') --review-interruption `
    --episode $Episode --seconds ([math]::Round($Hours*3600)) --requests $Requests --tokens $Tokens --note $Note --confirm $typed
if ($LASTEXITCODE -ne 0) { throw 'Disposition was not recorded.' }
