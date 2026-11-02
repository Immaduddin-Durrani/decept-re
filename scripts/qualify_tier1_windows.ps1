param([ValidateSet('All','Streaming')][string]$Mode='All')
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot 'data\portable-windows\venv\Scripts\python.exe'
if (-not(Test-Path -LiteralPath $python)) { throw 'Run setup_tier1_windows.ps1 first.' }
Write-Host 'Qualification only. All: actual isolated guest boot/oracle/park/restore checks, then6 hosted serialization probes per configured key.'
Write-Host 'No scientific outcomes are scored. VM qualification has a2h supervisor cap; provider probes have a1h cap.'
$typed=(Read-Host 'Type QUALIFY THIS PC').Trim().ToUpperInvariant()
if($typed -cne 'QUALIFY THIS PC'){throw 'Confirmation did not match; nothing launched.'}
Push-Location $projectRoot
try {
    if($Mode -eq 'All') {
        & $python -B -u -m portable.tier1_windows.qualify --mode vm --confirm $typed
        if($LASTEXITCODE -ne 0){throw 'VM qualification failed; preserve evidence.'}
    }
    & $python -B -u -m portable.tier1_windows.qualify --mode streaming --confirm $typed
    if($LASTEXITCODE -ne 0){throw 'Streaming qualification failed; preserve evidence.'}
} finally {Pop-Location}
