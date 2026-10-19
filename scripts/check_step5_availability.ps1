param([switch]$Preview)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$runner=Join-Path $projectRoot 'scripts\check_step5_availability.py'
if ($Preview) { & $python -B $runner; exit $LASTEXITCODE }
$claimPath=Join-Path $projectRoot 'data\nim-step5-health\v1\ALLOWANCE.json'
if (Test-Path -LiteralPath $claimPath) {
    $claim=Get-Content -LiteralPath $claimPath -Raw | ConvertFrom-Json
    Write-Host "Already claimed ($($claim.status)); no automatic repeat. Saved report: $(Join-Path $claim.output 'SUMMARY.json')"
    return
}
Write-Host 'Step5-only endpoint availability diagnostic. No VM, calibration resume or Tier 1 launch.'
Write-Host 'Separate allowance: at most TWO requests (catalogue + one exact-model arithmetic stream), 32,768 reported/reserved tokens, 210 seconds overall.'
Write-Host 'Catalogue cap30s; generation cap512; inference cap120s; no retries. Sequential, using the shared 3s pacing gate.'
Write-Host 'Architecture6.14: this is a new small diagnostic allowance; existing calibration spending/remaining limits stay unchanged.'
$answer=Read-Host 'Type CHECK STEP5 to authorize this diagnostic only'
if ($answer -cne 'CHECK STEP5') { throw 'Not authorized. No request started.' }
& $python -B -u $runner --run
if ($LASTEXITCODE -ne 0) { throw 'Diagnostic stopped. Preserve the printed report and ledger; do not repeat the old campaign launcher.' }
