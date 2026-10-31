param([Parameter(Mandatory=$true)][int]$Slice)
# Graceful stop: the current assignment finishes and is saved, then the slice halts. Nothing is killed or deleted.
$ErrorActionPreference='Stop'
$out=Join-Path ([IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))) ('data\tier1-campaign\calibrated-v3\runs\slice-{0:D3}' -f $Slice)
New-Item -ItemType File -Force -Path (Join-Path $out 'STOP_REQUESTED') | Out-Null
Write-Host 'Stop requested. The current assignment will finish (up to ~3.3 h) and be saved; no new one starts.'
