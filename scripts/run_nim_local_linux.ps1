param([int]$AssetDownloadPid = 0, [string]$Config = 'configs/nim_local_linux.json')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
if ($AssetDownloadPid -gt 0) {
    Write-Output 'Waiting for the existing asset transfer before checksum validation and tests.'
    $download = Get-Process -Id $AssetDownloadPid -ErrorAction SilentlyContinue
    if ($download) { Wait-Process -Id $AssetDownloadPid -Timeout 1800 }
}
$settings = Get-Content -LiteralPath $Config -Raw | ConvertFrom-Json
$runner = 'decept_re.kaggle.local_linux'
if ($settings.runner) {
    if ($settings.runner -notin @('decept_re.kaggle.local_reliability','decept_re.kaggle.paper_prepare','decept_re.kaggle.followup')) { throw 'Unsupported local runner.' }
    $runner = $settings.runner
}
& (Join-Path $projectRoot '.venv/Scripts/python.exe') -u -m $runner --config $Config
exit $LASTEXITCODE
