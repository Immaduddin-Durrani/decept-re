# Resume public artifacts with visible progress, then verify hashes and probe locally.
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $taskRoot
$taskPython = Join-Path $taskRoot 'venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) {
    throw 'Create venv with --system-site-packages first so global CUDA PyTorch is reused.'
}
$taskProfile = Get-Content -LiteralPath 'configs/local_gpu_debug.json' -Raw | ConvertFrom-Json
$taskServing = (Get-Content -LiteralPath 'configs/kaggle_pilot.json' -Raw | ConvertFrom-Json).serving
$taskDownloads = @(
    @{ Url = $taskProfile.backend_url; Path = "$($taskProfile.root)/windows-backend.zip"; Bytes = $taskProfile.backend_bytes },
    @{ Url = $taskServing.weights_url; Path = $taskProfile.weights_path; Bytes = $taskServing.weights_bytes }
)
foreach ($taskDownload in $taskDownloads) {
    $taskTarget = Join-Path $taskRoot $taskDownload.Path
    if (Test-Path -LiteralPath $taskTarget) { continue }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $taskTarget) | Out-Null
    $taskPartial = "$taskTarget.partial"
    $taskBytes = 0
    if (Test-Path -LiteralPath $taskPartial) {
        $taskBytes = (Get-Item -LiteralPath $taskPartial).Length
    }
    if ($taskBytes -gt $taskDownload.Bytes) { throw 'Partial file exceeds pinned artifact size.' }
    if ($taskBytes -lt $taskDownload.Bytes) {
        Write-Host "Resuming $($taskDownload.Path) from $taskBytes bytes"
        & curl.exe --progress-bar --location --fail --continue-at - --connect-timeout 20 --retry 3 --retry-delay 5 --output $taskPartial $taskDownload.Url
        if ($LASTEXITCODE -ne 0) { throw 'Download interrupted. Run this script again to resume.' }
    }
}
Write-Host 'Checking pinned hashes, reusing global CUDA DLLs, then running local GPU format probes.'
& $taskPython -u -m decept_re.serving.local_debug
if ($LASTEXITCODE -ne 0) {
    throw 'Local GPU checks failed. Share data/local-gpu-debug/LOCAL_GPU_STATUS.json and MODEL_PROBE.json if present.'
}
Write-Host 'Local GPU format checks passed. Results: data/local-gpu-debug/LOCAL_GPU_STATUS.json'
