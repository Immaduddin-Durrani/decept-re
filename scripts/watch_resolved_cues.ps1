param([Parameter(Mandatory=$true)][string]$Output)
$ErrorActionPreference = 'Stop'
$out = [IO.Path]::GetFullPath($Output)
Write-Host "Resolved clue validation: $out"
Write-Host 'Ctrl+C stops this viewer only. SUMMARY.json records the terminal outcome.'
$seen = 0
$lastClock = ''
while ($true) {
    $progress = Join-Path $out 'PROGRESS.jsonl'
    if (Test-Path -LiteralPath $progress) {
        $lines = @(Get-Content -LiteralPath $progress)
        while ($seen -lt $lines.Count) {
            try {
                $row = $lines[$seen] | ConvertFrom-Json
                Write-Host ('{0,8:N1}s | {1} | {2}' -f $row.elapsed_s, $row.stage, $row.event)
                if ($row.event -eq 'EPISODE_COMPLETED') { Write-Host ("Completed: {0}/{1}" -f $row.completed,$row.total) }
                if ($row.event -eq 'BUILD_PROGRESS') { Write-Host ("Binaries: {0}/{1} | {2} | {3}" -f $row.completed,$row.total,$row.program_id,$row.variant) }
                if ($row.reason) { Write-Host $row.reason }
                $seen++
            } catch { break } # A partly written last line is retried next poll.
        }
    }
    $summaryPath = Join-Path $out 'SUMMARY.json'
    if (Test-Path -LiteralPath $summaryPath) {
        $report = Get-Content -LiteralPath $summaryPath -Raw | ConvertFrom-Json
        Write-Host "STATUS: $($report.status)"
        if ($report.error) { Write-Host "Reason: $($report.error)" }
        Write-Host "Report: $summaryPath"
        if ($report.status -eq 'canonical_build_passed_reviews_pending') {
            Write-Host "Common prompt: $(Join-Path $out 'review-bundles\ONE_PROMPT.txt')"
            Write-Host "Fresh reviewer A: $(Join-Path $out 'review-bundles\REVIEWER_A.zip')"
            Write-Host "Fresh reviewer B: $(Join-Path $out 'review-bundles\REVIEWER_B.zip')"
            Write-Host 'Use the same prompt once per fresh chat with its assigned ZIP. Ordered file-reading/writing tools are required.'
        }
        break
    }
    $processPath = Join-Path $out 'PROCESS.json'
    if (Test-Path -LiteralPath $processPath) {
        $metadata = Get-Content -LiteralPath $processPath -Raw | ConvertFrom-Json
        $running = Get-Process -Id $metadata.pid -ErrorAction SilentlyContinue
        $identityMatches = $false
        if ($running) {
            $identityMatches = $running.StartTime.ToUniversalTime().Ticks -eq ([datetime]$metadata.start_time).ToUniversalTime().Ticks
        }
        if (-not $identityMatches) {
            Start-Sleep -Seconds 2
            if (Test-Path -LiteralPath $summaryPath) { continue }
            Write-Host 'Supervisor exited without a summary. Preserve all files and inspect RUNNER_ERROR.log and ERROR.log.'
            break
        }
    }
    Start-Sleep -Seconds 2
}

