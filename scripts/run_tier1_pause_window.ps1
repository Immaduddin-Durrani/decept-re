param([Parameter(Mandatory=$true)][string]$Assignment,[ValidateRange(4,18)][double]$Hours=12)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$assignmentCandidate=if([IO.Path]::IsPathRooted($Assignment)){$Assignment}else{Join-Path $projectRoot $Assignment}
$assignmentPath=(Resolve-Path -LiteralPath $assignmentCandidate -ErrorAction Stop).ProviderPath
$env:TIER1_ORIGINAL_ASSIGNMENT=$assignmentPath
Push-Location $projectRoot
try {
    $expected=('AUTHORIZE EMH WINDOW {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
    Write-Host 'Soft window:15min cutoff;finish current turn and verified VM save;overrun possible. Same command resumes paused work first.'
    Write-Host 'Original PC only: only your540 owned cells. Completed results are skipped; interrupted cells require reviewed recovery.'
    Write-Host 'All three models: maximum4 attempts per turn; HTTP502/empty/premature stream backoff30/60/120s (one key60/60/120s); original budgets remain. Other failures halt.'
    $typed=(Read-Host "Type $expected").Trim().ToUpperInvariant()
    if($typed -cne $expected){throw 'Confirmation mismatch; nothing launched.'}
    & .\.venv\Scripts\python.exe -B -u .\tools\route_screen\tier1_emh_handoff_assigned_run.py --run --hours $Hours --confirm $expected
    if($LASTEXITCODE -ne 0){throw 'Assigned window halted; preserve evidence. Do not reopen an interrupted episode without review.'}
} finally {Pop-Location}
