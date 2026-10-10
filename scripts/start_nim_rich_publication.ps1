$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$reportRoot = Join-Path $taskRoot 'data/nim-rich-kaggle-publication'
$pidFile = Join-Path $reportRoot 'PROCESS.json'
if (Test-Path -LiteralPath $pidFile) {
    $old = Get-Content -LiteralPath $pidFile -Raw | ConvertFrom-Json
    $live = Get-Process -Id $old.pid -ErrorAction SilentlyContinue
    if ($live -and $live.StartTime.ToUniversalTime().ToString('o') -eq $old.start_time) {
        throw 'Publication already running; use the progress log.'
    }
}
$process = Start-Process -FilePath (Join-Path $taskRoot '.venv/Scripts/python.exe') `
    -ArgumentList @('-u', ('"' + (Join-Path $PSScriptRoot 'publish_nim_rich_assets.py') + '"')) `
    -WorkingDirectory $taskRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $reportRoot 'PUBLICATION.log') `
    -RedirectStandardError (Join-Path $reportRoot 'PUBLICATION_ERROR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o')} |
    ConvertTo-Json | Set-Content -LiteralPath $pidFile
Write-Host "Started private asset publication, PID $($process.Id). No inference starts."
Write-Host "Monitor: Get-Content '$reportRoot/PUBLICATION.log' -Tail 15 -Wait"
