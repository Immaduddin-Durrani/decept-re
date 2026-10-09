param([ValidateSet('validation','static','readiness','virtual-episodes')][string]$Phase='readiness')
$projectRoot = Split-Path -Parent $PSScriptRoot
$reportRelative = "data/nim-local-debug/$Phase"
$reportRoot = Join-Path $projectRoot $reportRelative
New-Item -ItemType Directory -Path $reportRoot -Force | Out-Null
$pidPath = Join-Path $reportRoot 'PROCESS.json'
if (Test-Path -LiteralPath $pidPath) {
    $previous = Get-Content -LiteralPath $pidPath -Raw | ConvertFrom-Json
    $existing = Get-Process -Id $previous.pid -ErrorAction SilentlyContinue
    if ($existing -and $existing.StartTime.ToUniversalTime().ToString('o') -eq $previous.start_time) {
        throw 'A debug batch is already running. Use the viewer instead.'
    }
}
$interpreter = Join-Path $projectRoot '.venv/Scripts/python.exe'
$launchArguments = @('scripts/nim_local_debug.py','--phase',$Phase,'--output',$reportRelative)
if ($Phase -eq 'virtual-episodes') {
    if (Test-Path -LiteralPath (Join-Path $reportRoot 'SUMMARY.json')) {
        throw 'Virtual episode reports already exist; preserve them before starting another batch.'
    }
    $launchArguments = @('scripts/nim_local_episode.py','--output',$reportRelative)
}
$process = Start-Process -FilePath $interpreter -ArgumentList $launchArguments `
    -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $reportRoot 'CONSOLE.log') `
    -RedirectStandardError (Join-Path $reportRoot 'ERROR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');phase=$Phase} |
    ConvertTo-Json | Set-Content -LiteralPath $pidPath
if ($Phase -eq 'virtual-episodes') {
    Write-Host "Started PID $($process.Id), eight virtual episodes, at most 48 calls. Estimate 3-12 minutes; 20-second requests."
} else {
    Write-Host "Started PID $($process.Id), $Phase. Estimate 1-4 minutes; 10-minute scheduling limit, 20-second requests."
}
Write-Host "Monitor: & '$PSScriptRoot/watch_nim_local_debug.ps1' -ReportDirectory '$reportRelative'"
Write-Host "Reports: $reportRoot"
