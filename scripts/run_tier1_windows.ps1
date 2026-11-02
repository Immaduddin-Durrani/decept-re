param([string]$Assignment,[ValidateRange(4,18)][double]$Hours=12,[switch]$Status)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot 'data\portable-windows\venv\Scripts\python.exe'
if(-not(Test-Path -LiteralPath $python)){throw 'Run setup_tier1_windows.ps1 first.'}
if($Assignment){$taskAssignment=if([IO.Path]::IsPathRooted($Assignment)){$Assignment}else{Join-Path $projectRoot $Assignment};$env:TIER1_WINDOWS_ASSIGNMENT=(Resolve-Path -LiteralPath $taskAssignment).ProviderPath}
Push-Location $projectRoot
try {
    if($Status){& $python -B -m portable.tier1_windows.runner --status;return}
    if(-not $Assignment){throw 'Provide the coordinator-assigned JSON file with -Assignment.'}
    $expected=('AUTHORIZE PORTABLE WINDOW {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
    Write-Host 'Portable Windows worker: same task binaries, model profiles,24turns, episode budgets and single-VM policy.'
    Write-Host "This worker runs only its assigned episodes, for up to $Hours hours. Completed local episodes are skipped."
    Write-Host 'Full-episode reservation may stop the window about3.4h early. Infrastructure NA halts for review.'
    $typed=(Read-Host "Type $expected").Trim().ToUpperInvariant()
    if($typed -cne $expected){throw 'Confirmation did not match; nothing launched.'}
    & $python -B -u -m portable.tier1_windows.runner --run --hours $Hours --confirm $expected
    if($LASTEXITCODE -ne 0){throw 'Worker stopped with an error; preserve evidence before retrying.'}
} finally {Pop-Location}
