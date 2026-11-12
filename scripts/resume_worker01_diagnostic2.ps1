param([ValidateRange(4,24)][double]$Hours=12)
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$expected=('AUTHORIZE WORKER01 DIAGNOSTIC2 {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
Write-Host 'One fresh diagnostic first (separate result, original held); then pending nonMuse, pending Muse, deferred Muse. Saved budgets retained for continuations. Historical qualification waiver disclosed, not a new pass.'
if((Read-Host "Type $expected").Trim().ToUpperInvariant() -cne $expected){throw 'Confirmation mismatch; no launch.'}
Push-Location $root
try {
 & .\.venv\Scripts\python.exe -B -u .\scripts\run_worker01_diagnostic2.py --hours $Hours --confirm $expected
 if($LASTEXITCODE -ne 0){throw 'Run/review gate halted; preserve one-shot claim and all evidence.'}
} finally {Pop-Location}
