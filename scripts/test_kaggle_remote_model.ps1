param([string]$Url = '')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $projectRoot '.env'
if (-not (Test-Path -LiteralPath $envFile)) { throw 'Project .env is missing.' }
if (-not $Url) { $Url = Read-Host 'Paste the HTTPS URL from Kaggle READY' }
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$client = Join-Path $PSScriptRoot 'test_kaggle_remote_model.py'
Write-Output 'START | Token loaded from project .env. One model message, then shutdown. No VM boot.'
& $python -u $client --url $Url --env-file $envFile --output (Join-Path $projectRoot 'data\remote-t4-client\results')
if ($LASTEXITCODE -ne 0) { throw 'Test or shutdown was not confirmed. See saved results and the Kaggle notebook log.' }
