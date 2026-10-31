param([Parameter(Mandatory=$true)][int]$Slice,[Parameter(Mandatory=$true)][double]$Hours,
      [Parameter(Mandatory=$true)][int]$Requests,[Parameter(Mandatory=$true)][long]$Tokens)
# Records YOUR bounded authorization for one fixed 10-assignment slice. Starts nothing, spends nothing.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$runtime=Join-Path $projectRoot 'tools\route_screen\tier1_campaign_runtime.py'
$seconds=[math]::Round($Hours*3600)
$expected=('AUTHORIZE SLICE {0} {1}H {2}REQ {3}TOK' -f $Slice,('{0:N2}' -f ($seconds/3600)).Replace(',',''),$Requests,$Tokens)
Write-Host "Slice $Slice = 10 fixed assignments from the frozen 900. This is real academic data; results are never discarded or replayed."
Write-Host ('You are authorizing at most: {0:N2} hours, {1} provider attempts, {2:N0} tokens (reported + unknown reserved).' -f ($seconds/3600),$Requests,$Tokens)
Write-Host 'One episode needs about 3.32 h / 192 attempts / 1.1M tokens at its caps; checks before the slice add up to about 1.1 h / 24 attempts / 0.5M tokens.'
Write-Host 'A small cap simply stops early with a clear reason; it never overspends. Nothing runs until you launch separately.'
Write-Host "To confirm, type exactly:  $expected"
$typed=Read-Host 'Confirmation'
& $python -B $runtime --authorize --slice $Slice --seconds $seconds --requests $Requests --tokens $Tokens --confirm $typed
if ($LASTEXITCODE -ne 0) { throw 'Authorization was not recorded.' }
