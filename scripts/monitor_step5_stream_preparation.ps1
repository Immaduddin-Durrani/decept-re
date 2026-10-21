param()
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$reviewFolder=Join-Path $projectRoot 'data\tier0-budget-calibration\reviewed-step5-stream-v15'
function Get-PreparationProcess {
    @(Get-CimInstance Win32_Process | Where-Object {
        $_.Name -like 'python*' -and $_.CommandLine -match 'budget_calibration_stream_continuation\.py'
    })
}
Write-Host 'Read-only monitor. Does not launch calibration or repeat evidence hashing. Ctrl+C closes this monitor only.'
Write-Host 'Hash verification provides no percentage. This shows process status and whether the sealed review has been written.'
$seenProcess=$false
while ($true) {
    $running=@(Get-PreparationProcess)
    $reviewWritten=Test-Path -LiteralPath (Join-Path $reviewFolder 'REVIEW.json')
    if ($running.Count -eq 0) {
        if ($seenProcess) { Write-Host 'Preparation process ended.' }
        else { Write-Host 'No preparation process is currently running; it may already have finished.' }
        Write-Host "Sealed review present: $reviewWritten"
        Write-Host 'Process exit alone does not confirm validation passed. Tell Codex this result to retrieve the final check outcome before launch.'
        break
    }
    $seenProcess=$true
    $stage=if ($reviewWritten) { 'Review written; final historical validation running' } else { 'Historical evidence verification running' }
    Write-Host ('{0} | {1} | PID {2}' -f (Get-Date -Format 'HH:mm:ss'),$stage,($running.ProcessId -join ','))
    Start-Sleep -Seconds 15
}
