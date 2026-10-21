param()
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$prepRoot=Join-Path $projectRoot 'data\tier0-budget-calibration'
$progressPath=Join-Path $prepRoot 'RESTORE_RETRY_PREPARATION_PROGRESS.json'
$receiptPath=Join-Path $prepRoot 'RESTORE_RETRY_PREPARATION_STATUS.json'
$reviewPath=Join-Path $prepRoot 'reviewed-restore-retry-v17\REVIEW.json'
function Assert-Prepared {
    $progress=Get-Content -LiteralPath $progressPath -Raw | ConvertFrom-Json
    $receipt=Get-Content -LiteralPath $receiptPath -Raw | ConvertFrom-Json
    if ($progress.stage -ne 'passed' -or $receipt.status -ne 'passed') { throw 'Preparation has not passed; calibration stays paused.' }
    if ((Get-FileHash -LiteralPath $reviewPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $receipt.review_sha256) { throw 'Prepared review changed; do not launch.' }
}
if ((Test-Path -LiteralPath $progressPath) -and (Test-Path -LiteralPath $receiptPath) -and (Test-Path -LiteralPath $reviewPath)) {
    $saved=Get-Content -LiteralPath $progressPath -Raw | ConvertFrom-Json
    if ($saved.stage -eq 'passed') { Assert-Prepared; Write-Host 'Existing successful preparation reused; no repeated tests or hashing.'; return }
}
Write-Host 'Offline preparation only: tests, then historical evidence hashing. No API or VM launch in this stage.'
Write-Host 'Progress every15s. Hash checks have no percentage. Ctrl+C closes the monitor only; preparation can continue.'
$processPath=Join-Path $prepRoot 'RESTORE_RETRY_PREPARATION_PROCESS.json'
$process=$null
if (Test-Path -LiteralPath $processPath) {
    $prior=Get-Content -LiteralPath $processPath -Raw | ConvertFrom-Json
    $existing=Get-Process -Id $prior.pid -ErrorAction SilentlyContinue
    if ($existing -and $existing.StartTime.ToUniversalTime().ToString('o') -eq $prior.start_time) { $process=$existing; Write-Host 'Monitoring the already-running preparation.' }
}
if (-not $process) {
    $python=Join-Path $projectRoot '.venv\Scripts\python.exe'
    $helper=Join-Path $PSScriptRoot 'prepare_budget_calibration_restore.py'
    $process=Start-Process -FilePath $python -ArgumentList @('-B','-u',('"'+$helper+'"')) -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $prepRoot 'RESTORE_RETRY_PREPARATION.log') -RedirectStandardError (Join-Path $prepRoot 'RESTORE_RETRY_PREPARATION_ERROR.log')
    @{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o')} | ConvertTo-Json | Set-Content -LiteralPath $processPath -Encoding UTF8
}
do {
    $process.Refresh()
    if (Test-Path -LiteralPath $progressPath) {
        $state=Get-Content -LiteralPath $progressPath -Raw | ConvertFrom-Json
        Write-Host ('{0} | {1} | PID {2}' -f (Get-Date -Format 'HH:mm:ss'),$state.stage,$process.Id)
    } else { Write-Host "Preparation starting; PID $($process.Id)" }
    if (-not $process.HasExited) { Start-Sleep -Seconds 15 }
} while (-not $process.HasExited)
Assert-Prepared
$state=Get-Content -LiteralPath $progressPath -Raw | ConvertFrom-Json
Write-Host "Preparation passed: $($state.offline_tests_passed) offline checks; evidence verified."
