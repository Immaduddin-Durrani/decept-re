param([ValidateRange(4,24)][double]$Hours=24)
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$expected=('AUTHORIZE WORKER01 TAIL402 {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
Write-Host '402adoption and published exact36donor release required. NonMuse before allMuse;existing saved budgets retained. Existing qualification checks/historical waiver disclosures remain.'
$typed=(Read-Host "Type $expected").Trim().ToUpperInvariant()
if($typed -cne $expected){throw 'Confirmation mismatch;no launch.'}
Push-Location $root
try {
 & .\.venv\Scripts\python.exe -B -u .\scripts\run_worker01_tail402.py --run --hours $Hours --confirm $expected
 if($LASTEXITCODE -ne 0){throw 'Readiness/recovery gate failed or run halted;preserve all evidence.'}
} finally {Pop-Location}
