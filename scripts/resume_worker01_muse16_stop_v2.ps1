param([ValidateRange(4,24)][double]$Hours=18)
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$expected=('AUTHORIZE WORKER01 EQUALTAIL366 {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
Write-Host 'Reviewed Muse checkpoint16: retry pending turn17; retain22requests,122880unknown reservation and original budgets. Fresh guest restores saved decompiled C;Ghidra internal project/log and RAM are not restored. One-shot claim;no completed tool replay.'
$typed=(Read-Host "Type $expected").Trim().ToUpperInvariant()
if($typed -cne $expected){throw 'Confirmation mismatch; nothing launched.'}
Push-Location $root
try {
 & .\.venv\Scripts\python.exe -B -u .\scripts\run_worker01_muse16_stop_v2.py --run --hours $Hours --confirm $expected
 if($LASTEXITCODE -ne 0){throw 'Run halted. Preserve the recovery claim and all evidence;review before reuse.'}
} finally {Pop-Location}
