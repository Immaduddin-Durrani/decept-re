param()
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$freezeRoot=Join-Path $projectRoot 'data\tier1-freeze'
New-Item -ItemType Directory -Force -Path $freezeRoot | Out-Null
$lock=[IO.File]::Open((Join-Path $freezeRoot 'CALIBRATED_V3_PREPARATION.lock'),[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
try {
    $statusPath=Join-Path $freezeRoot 'CALIBRATED_V3_PREPARATION.json'
    $processPath=Join-Path $freezeRoot 'CALIBRATED_V3_PREPARATION_PROCESS.json'
    $sealedPath=Join-Path $freezeRoot 'calibrated-v3\FREEZE.json'
    Write-Host 'Offline Tier1 freeze only: mocked tests, integrity verification, tokenizer admission and sealing. No API, VM or Tier1 launch.'
    Write-Host 'Historical verification can take minutes. Progress every15s; hashes report bytes/files, not an exact percentage.'
    $process=$null
    if (Test-Path -LiteralPath $processPath) {
        $prior=Get-Content -LiteralPath $processPath -Raw | ConvertFrom-Json
        $existing=Get-Process -Id $prior.pid -ErrorAction SilentlyContinue
        if ($existing -and $existing.StartTime.ToUniversalTime().ToString('o') -eq $prior.start_time) { $process=$existing }
    }
    if (-not $process) {
        if (Test-Path -LiteralPath $sealedPath) { Write-Host "Existing seal: $sealedPath. Recheck compact release and handoff only; no repeated historical verification." }
        if (Test-Path -LiteralPath $statusPath) {
            $priorStatus=Get-Content -LiteralPath $statusPath -Raw | ConvertFrom-Json
            if ($priorStatus.stage -eq 'failed' -and -not (Test-Path -LiteralPath $sealedPath)) { throw 'Previous preparation failed; preserve its logs and report the error before retrying.' }
        }
        $python=Join-Path $projectRoot '.venv\Scripts\python.exe'
        $helper=Join-Path $PSScriptRoot 'prepare_tier1_calibrated_freeze.py'
        $process=Start-Process -FilePath $python -ArgumentList @('-B','-u',('"'+$helper+'"')) -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput (Join-Path $freezeRoot 'CALIBRATED_V3_PREPARATION.log') -RedirectStandardError (Join-Path $freezeRoot 'CALIBRATED_V3_PREPARATION_ERROR.log')
        @{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o')} | ConvertTo-Json |
            Set-Content -LiteralPath $processPath -Encoding UTF8
    }
    Write-Host "Preparation PID $($process.Id). Ctrl+C closes this viewer only."
    do {
        $process.Refresh()
        if (Test-Path -LiteralPath $statusPath) {
            $state=Get-Content -LiteralPath $statusPath -Raw | ConvertFrom-Json
            Write-Host "$(Get-Date -Format HH:mm:ss) | $($state.stage) | elapsed $($state.elapsed_s)s"
            if ($null -ne $state.bytes_read) { Write-Host ('Read {0:N2} GiB; verified {1} files' -f ($state.bytes_read/1GB),$state.files_verified) }
            if ($state.error) { Write-Host $state.error }
        } else { Write-Host 'Preparation starting...' }
        if (-not $process.HasExited) { Start-Sleep -Seconds 15 }
    } while (-not $process.HasExited)
    $state=Get-Content -LiteralPath $statusPath -Raw | ConvertFrom-Json
    if ($state.stage -ne 'sealed' -or -not (Test-Path -LiteralPath $sealedPath)) { throw 'Freeze was not confirmed. Report preparation status/logs; nothing has launched.' }
    Write-Host "SEALED: $sealedPath"
    Write-Host 'Tier1 remains unlaunched. No provider expenditure authorized. Report this result to Codex before deployment preparation.'
} finally { $lock.Dispose() }
