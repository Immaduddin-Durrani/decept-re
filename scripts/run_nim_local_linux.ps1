param([int]$AssetDownloadPid = 0, [string]$Config = 'configs/nim_local_linux.json')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
if ($AssetDownloadPid -gt 0) {
    Write-Output 'Waiting for the existing asset transfer before checksum validation and tests.'
    $download = Get-Process -Id $AssetDownloadPid -ErrorAction SilentlyContinue
    if ($download) { Wait-Process -Id $AssetDownloadPid -Timeout 1800 }
}
& (Join-Path $projectRoot '.venv/Scripts/python.exe') -u -m decept_re.kaggle.local_linux --config $Config
exit $LASTEXITCODE
