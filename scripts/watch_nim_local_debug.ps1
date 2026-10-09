param([string]$ReportDirectory = 'data/nim-local-debug/structured')
$projectRoot = Split-Path -Parent $PSScriptRoot
$reportRoot = [System.IO.Path]::GetFullPath((Join-Path $projectRoot $ReportDirectory))
if (-not $reportRoot.StartsWith((Join-Path $projectRoot 'data') + [System.IO.Path]::DirectorySeparatorChar)) {
    throw 'Reports must be inside project data.'
}
Write-Host "Watching $reportRoot (Ctrl+C stops this viewer only)."
while ($true) {
    $summaryPath = Join-Path $reportRoot 'SUMMARY.json'
    if (Test-Path -LiteralPath $summaryPath) {
        $summary = Get-Content -LiteralPath $summaryPath -Raw | ConvertFrom-Json
        Clear-Host
        Write-Host "Status: $($summary.status) | Calls: $($summary.requests) | Reported tokens: $($summary.actual_tokens) | Seconds: $($summary.elapsed_s)"
        $summary.records | Select-Object case,status,http_status,expected_result_passed,virtual_task_solved,termination,actual_reference_dispatch_passed,duration_s | Format-Table -AutoSize
        if ($summary.status -ne 'running') { break }
    }
    Start-Sleep -Seconds 5
}
Write-Host "Finished. Report: $summaryPath"
