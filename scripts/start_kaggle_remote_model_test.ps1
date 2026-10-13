param([string]$QuotaHours = '')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
if (-not $QuotaHours) { $QuotaHours = Read-Host 'How many Kaggle GPU hours remain right now? (minimum 2.5)' }
Write-Output 'START | Private T4x2 notebook -> one model message -> shutdown -> saved reports. No VM boot.'
& (Join-Path $projectRoot '.venv\Scripts\python.exe') -u (Join-Path $PSScriptRoot 'start_kaggle_remote_model_test.py') --quota-hours $QuotaHours
if ($LASTEXITCODE -ne 0) { throw 'Automated test did not fully complete. See ERROR and RESULTS_SAVED above; do not relaunch blindly.' }
