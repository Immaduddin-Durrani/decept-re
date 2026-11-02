param([Parameter(Mandatory=$true)][string]$Assignment,[ValidateRange(4,12)][double]$Hours=12)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$assignmentCandidate=if([IO.Path]::IsPathRooted($Assignment)){$Assignment}else{Join-Path $projectRoot $Assignment}
$assignmentPath=(Resolve-Path -LiteralPath $assignmentCandidate -ErrorAction Stop).ProviderPath
Push-Location $projectRoot
try {
    & .\.venv\Scripts\python.exe -B .\tools\route_screen\tier1_emh_pending_recovery.py --check
    if($LASTEXITCODE -ne 0){throw 'Recovery validation failed; nothing launched.'}
    $expected=('RESUME ASSIGNED WINDOW {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
    Write-Host 'Original PC only: reviewed pending Mistral submission scoring, then only your540 owned cells. Twenty completed results stay untouched.'
    Write-Host 'All three models: maximum4 attempts per turn; HTTP502/zero-byte response backoff15/30/60s; original budgets remain. Other failures halt.'
    $typed=(Read-Host "Type $expected").Trim().ToUpperInvariant()
    if($typed -cne $expected){throw 'Confirmation mismatch; nothing launched.'}
    & .\.venv\Scripts\python.exe -B -u .\tools\route_screen\tier1_emh_pending_recovery.py --run --assignment $assignmentPath --hours $Hours --confirm $expected
    if($LASTEXITCODE -ne 0){throw 'Assigned window halted; preserve evidence. Do not reopen an interrupted episode without review.'}
} finally {Pop-Location}
