param([int]$AssetDownloadPid = 0, [string]$Config = 'configs/nim_local_linux.json', [switch]$AcceptSourceFix)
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
    if ($settings.runner -notin @('decept_re.kaggle.local_reliability','decept_re.kaggle.paper_prepare','decept_re.kaggle.followup','decept_re.kaggle.candidate_compatibility','decept_re.kaggle.scaffold_comparison','decept_re.kaggle.scaffold_repeat','decept_re.kaggle.control_exposure','decept_re.kaggle.retirement_recovery','decept_re.kaggle.cue_materials')) { throw 'Unsupported local runner.' }
    $runner = $settings.runner
}
if ($settings.custom_runtime) {
    if ($runner -ne 'decept_re.kaggle.candidate_compatibility' -or $settings.custom_runtime -ne 'scripts/nim_candidate_runtime.py') { throw 'Unsupported custom runtime.' }
    $runtimeArgs = @('-u', (Join-Path $projectRoot $settings.custom_runtime), '--config', $Config)
    if ($AcceptSourceFix) { $runtimeArgs += '--accept-source-fix' }
    & (Join-Path $projectRoot '.venv/Scripts/python.exe') @runtimeArgs
} else {
    & (Join-Path $projectRoot '.venv/Scripts/python.exe') -u -m $runner --config $Config
}
exit $LASTEXITCODE
