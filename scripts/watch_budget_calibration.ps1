param([Parameter(Mandatory=$true)][string]$Output)
$ErrorActionPreference='Stop'
$out=[IO.Path]::GetFullPath($Output)
Write-Host "Separate calibration: $out"
Write-Host 'Ctrl+C closes this viewer only. The bounded supervised workload continues.'
$seen=0
while ($true) {
    $progress=Join-Path $out 'PROGRESS.jsonl'
    if (Test-Path -LiteralPath $progress) {
        $lines=@(Get-Content -LiteralPath $progress)
        while ($seen -lt $lines.Count) {
            try { $row=$lines[$seen] | ConvertFrom-Json } catch { break }
            Write-Host ('{0,9:N1}s | {1} | {2}' -f $row.elapsed_s,$row.stage,$row.event)
            if ($null -ne $row.completed) { Write-Host "Progress: $($row.completed)/$($row.total) $($row.program) $($row.variant)" }
            if ($null -ne $row.outcome) { Write-Host "Solved=$($row.outcome); turns=$($row.steps); stop=$($row.termination)" }
            if ($row.reason) { Write-Host $row.reason }
            $seen++
        }
    }
    $summary=Join-Path $out 'SUMMARY.json'
    if (Test-Path -LiteralPath $summary) {
        $result=Get-Content -LiteralPath $summary -Raw | ConvertFrom-Json
        Write-Host "STATUS: $($result.status)"
        if ($result.error) { Write-Host "Reason: $($result.error)" }
        Write-Host "Summary: $summary"
        Write-Host "Diagnostics: $(Join-Path $out 'DIAGNOSTICS.json')"
        Write-Host 'Calibration only. Settings are not automatically adopted; Tier 1 remains paused.'
        break
    }
    $processPath=Join-Path $out 'PROCESS.json'
    if (Test-Path -LiteralPath $processPath) {
        $metadata=Get-Content -LiteralPath $processPath -Raw | ConvertFrom-Json
        $live=Get-Process -Id $metadata.pid -ErrorAction SilentlyContinue
        $matches=$false
        if ($live) { $matches=$live.StartTime.ToUniversalTime().Ticks -eq ([datetime]$metadata.start_time).ToUniversalTime().Ticks }
        if (-not $matches) {
            Start-Sleep -Seconds 2
            if (Test-Path -LiteralPath $summary) { continue }
            Write-Host 'Supervisor exited without summary. Preserve allowance, API ledger and all files; inspect RUNNER_ERROR.log and WORKER_ERROR.log.'
            break
        }
    }
    Start-Sleep -Seconds 2
}
