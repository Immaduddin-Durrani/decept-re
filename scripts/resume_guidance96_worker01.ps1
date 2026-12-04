param([ValidateRange(4,24)][double]$Hours=12,[switch]$Run)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot)
$options=@('-B','-u','-m','portable.tier1_windows.guidance96_worker01_recovery','--hours',$Hours.ToString([Globalization.CultureInfo]::InvariantCulture))
if($Run){$options+='--run'}
& '.\.venv\Scripts\python.exe' @options
if($LASTEXITCODE -ne 0){throw 'Study halted; preserve recovery evidence for review.'}
