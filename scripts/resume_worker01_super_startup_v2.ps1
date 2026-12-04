param([ValidateRange(4,24)][double]$Hours=18)
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$expected=('AUTHORIZE WORKER01 EQUALTAIL366 {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
Write-Host 'Reviewed pre-model Super startup retry: turn1 not yet attempted. Sleep evidence retained;656.172seconds prior startup charge. Original366assignment and all completed results retained. One-shot recovery.'
$typed=(Read-Host "Type $expected").Trim().ToUpperInvariant()
if($typed -cne $expected){throw 'Confirmation mismatch; nothing launched.'}
Push-Location $root
try {
 & .\.venv\Scripts\python.exe -B -u .\scripts\run_worker01_super_startup_v2.py --run --hours $Hours --confirm $expected
 if($LASTEXITCODE -ne 0){throw 'Run halted. Preserve the recovery claim and all evidence;review before reuse.'}
} finally {Pop-Location}
