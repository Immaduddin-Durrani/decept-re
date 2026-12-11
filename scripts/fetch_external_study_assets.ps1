param([string]$Destination,[string]$Archive)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$releasePath=Join-Path $projectRoot 'docs\external-study-qualified-20261211\RELEASE.json'
$release=Get-Content -LiteralPath $releasePath -Raw | ConvertFrom-Json
if (-not $Destination) { $Destination=Join-Path $projectRoot 'data\external-study-assets\qualified-v1' }
if (-not $Archive) {
    $downloadFolder=Join-Path $projectRoot 'data\external-study-downloads\qualified-v1'
    New-Item -ItemType Directory -Path $downloadFolder -Force | Out-Null
    $Archive=Join-Path $downloadFolder $release.archive
    if (-not (Test-Path -LiteralPath $Archive)) {
        & gh release download $release.tag --repo Immaduddin-Durrani/decept-re --pattern $release.archive --dir $downloadFolder
        if ($LASTEXITCODE -ne 0) { throw 'Asset download failed; nothing installed.' }
    }
}
if (Test-Path -LiteralPath $Destination) {
    $installedManifest=Join-Path $Destination 'CORPUS.json'
    if (-not (Test-Path -LiteralPath $installedManifest)) { throw 'Destination exists without manifest; preserve it and use a new destination.' }
    if ((Get-FileHash -LiteralPath $installedManifest -Algorithm SHA256).Hash.ToLower() -ne $release.corpus_sha256) { throw 'Installed corpus differs from the pinned release.' }
    & $python -B (Join-Path $projectRoot 'tools\external_study\qualified_assets.py') verify $Destination
} else {
    & $python -B (Join-Path $projectRoot 'tools\external_study\qualified_assets.py') install --archive $Archive --release $releasePath --destination $Destination
}
if ($LASTEXITCODE -ne 0) { throw 'Asset verification failed; do not launch episodes.' }
Write-Host "Verified corpus: $Destination"
Write-Host 'Current dispatch queues: docs/external-study-milestones870-20261211 (M1 -> M2 -> M3 -> M4, global barriers).'
Write-Host 'Use those Git queues rather than the original schedules inside the asset ZIP.'
Write-Host 'No VM, model call or episode was launched.'
