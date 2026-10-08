# User-run large transfer: one verified private dataset, no GPU launch.
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $taskRoot
$taskPython = Join-Path $taskRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) { throw 'Project API environment .venv is missing.' }
& $taskPython -u -m decept_re.kaggle.recovery_dataset --backend-dir data/kaggle-pilot-results/e511dbc41376/recovery --weights data/local-models/qwen2.5-coder-7b-instruct-q4_k_m.gguf
if ($LASTEXITCODE -ne 0) { throw 'Recovery upload failed. Keep local artifacts and share the safe error.' }
Write-Host 'Recovery dataset is ready. Share the dataset result above; local cleanup and GPU launch can follow.'
