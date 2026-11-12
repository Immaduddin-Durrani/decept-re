param([ValidateRange(4,24)][double]$Hours=24)
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$expected=('AUTHORIZE WORKER01 REVIEW1 {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
Write-Host 'Retains all saved progress and budgets. Exhausted Mistral episode held unresolved; no failed-turn replay. Nondeferred nonMuse first; deferred last. Existing disclosed historical qualification policy remains.'
if ((Read-Host "Type $expected").Trim().ToUpperInvariant() -cne $expected){throw 'Confirmation mismatch; no launch.'}
Push-Location $root
try {
 & .\.venv\Scripts\python.exe -B -u .\scripts\run_worker01_tail402_review1.py --hours $Hours --confirm $expected
 if($LASTEXITCODE -ne 0){throw 'Run halted or review gate failed. Preserve evidence; do not replay automatically.'}
} finally {Pop-Location}
