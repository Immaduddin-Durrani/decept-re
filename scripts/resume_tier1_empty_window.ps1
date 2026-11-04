param([Parameter(Mandatory=$true)][string]$Assignment,[ValidateRange(4,18)][double]$Hours=12)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$assignmentCandidate=if([IO.Path]::IsPathRooted($Assignment)){$Assignment}else{Join-Path $projectRoot $Assignment}
$assignmentPath=(Resolve-Path -LiteralPath $assignmentCandidate -ErrorAction Stop).ProviderPath
Push-Location $projectRoot
try {
    & .\.venv\Scripts\python.exe -B .\tools\route_screen\resume_empty_with_waiver.py --history-waiver --check
    if($LASTEXITCODE -ne 0){throw 'Recovery validation failed; nothing launched.'}
    $expected=('RESUME ASSIGNED WINDOW {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
    Write-Host 'Explicit one-window waiver:current history qualification is NOT passed;older genuine receipt accepted up to48h. VM/integrity gates stay enforced.'
    Write-Host 'Shared4MiB stream cap;8192 generation tokens unchanged. Muse240s initialwait;Super/Mistral180s. Exhausted4transients save/defer until nextwindow;currentqueue continues.'
    Write-Host 'Empty-answer repair:wire-only omission logged;original turn15 response and8192-token charge retained. No limits changed.'
    Write-Host 'Original PC only: reviewed Mistral turn16 continuation, then only your540 owned cells. 108 completed results stay untouched.'
    Write-Host 'All three models: maximum4 attempts per turn; HTTP404/reviewed HTTP500/HTTP502/zero-byte response backoff30/60/120s (one key60/60/120s); original budgets remain. Other failures halt.'
    $typed=(Read-Host "Type $expected").Trim().ToUpperInvariant()
    if($typed -cne $expected){throw 'Confirmation mismatch; nothing launched.'}
    & .\.venv\Scripts\python.exe -B -u .\tools\route_screen\resume_empty_with_waiver.py --history-waiver --run --assignment $assignmentPath --hours $Hours --confirm $expected
    if($LASTEXITCODE -ne 0){throw 'Assigned window halted; preserve evidence. Do not reopen an interrupted episode without review.'}
} finally {Pop-Location}
