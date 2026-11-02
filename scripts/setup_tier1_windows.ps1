param(
    [Parameter(Mandatory=$true)][string]$QemuDirectory,
    [string]$Python='py',
    [string]$AssetsZip,
    [string]$ControlsZip,
    [string]$OutputDirectory
)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$localRoot=Join-Path $projectRoot 'data\portable-windows'
$venvPython=Join-Path $localRoot 'venv\Scripts\python.exe'
Push-Location $projectRoot
try {
    if (-not (Test-Path -LiteralPath $venvPython)) {
        if ([IO.Path]::GetFileNameWithoutExtension($Python) -eq 'py') {
            & $Python -3.12 -m venv (Join-Path $localRoot 'venv')
        } else { & $Python -m venv (Join-Path $localRoot 'venv') }
        if ($LASTEXITCODE -ne 0) { throw 'Install Windows x64 Python3.12 first, or pass -Python <python.exe>.' }
    }
    & $venvPython -m pip install --disable-pip-version-check --only-binary=:all: -r (Join-Path $projectRoot 'portable\tier1_windows\requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed; existing study environment was not changed.' }
    if (-not $AssetsZip -and -not $ControlsZip) {
        & $venvPython -B -u -m portable.tier1_windows.download
        if ($LASTEXITCODE -ne 0) { throw 'Download failed; use authenticated browser downloads with -AssetsZip and -ControlsZip instead.' }
        $AssetsZip=Join-Path $localRoot 'downloads\tier1-windows-assets-v1.zip'
        $ControlsZip=Join-Path $localRoot 'downloads\tier1-windows-controls-v1.zip'
    }
    if (-not $AssetsZip -or -not $ControlsZip) { throw 'Supply both ZIP paths or omit both to download.' }
    if (-not $OutputDirectory) { $OutputDirectory=Join-Path $localRoot 'worker' }
    & $venvPython -B -m portable.tier1_windows.setup --assets $AssetsZip --controls $ControlsZip --downloads (Join-Path $projectRoot 'portable\tier1_windows\DOWNLOADS.json') --qemu-directory $QemuDirectory --output $OutputDirectory
    if ($LASTEXITCODE -ne 0) { throw 'Portable setup validation failed; preserve its evidence.' }
    $envPath=Join-Path $projectRoot '.env'
    if (-not (Test-Path -LiteralPath $envPath)) { Copy-Item -LiteralPath (Join-Path $projectRoot 'portable\tier1_windows\env.example') -Destination $envPath }
    Write-Host 'Setup complete. Fill NVIDIA_KEY (BACKUP_NVIDIA_KEY optional) in local .env, then run qualify_tier1_windows.ps1.'
    Write-Host 'No study episodes, API calls or VMs were launched. Existing .venv and historical commands are unchanged.'
} finally { Pop-Location }
