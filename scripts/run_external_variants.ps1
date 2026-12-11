param([switch]$Check,[switch]$PrepareOnly,[string]$RunName)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
if ($Check) {
    Push-Location $projectRoot
    try {
        & $python -B -m pytest tools/external_study/test_variant_corpus.py tools/external_study/test_external_oracle.py -q
        if ($LASTEXITCODE -ne 0) { throw 'Offline checks failed; do not build.' }
    } finally { Pop-Location }
    return
}
if (-not $RunName) { $RunName=Get-Date -Format 'yyyyMMdd-HHmmss' }
if ($RunName -notmatch '^[A-Za-z0-9_-]+$') { throw 'RunName must contain only letters, digits, underscores or hyphens.' }
$prepared=Join-Path $projectRoot "data\external-variants\prepared-$RunName"
$output=Join-Path $projectRoot "data\external-variants\qualification-$RunName"
if ((Test-Path -LiteralPath $prepared) -or (Test-Path -LiteralPath $output)) { throw 'Use a new RunName; prior evidence is preserved.' }
Write-Host 'Preparing 30 programs / 300 variants. No model calls or research episodes.'
& $python -B -u (Join-Path $projectRoot 'tools\external_study\variant_corpus.py') prepare --out $prepared
if ($LASTEXITCODE -ne 0) { throw 'Preparation failed; compiler was not launched.' }
Write-Host "Private preparation: $prepared"
if ($PrepareOnly) { return }
Write-Host "Progress folder: $output"
Write-Host "Monitor in another PowerShell window: .\scripts\monitor_external_variants.ps1 -RunFolder `"$output`""
Write-Host 'Qualification stops on the first failed contract/cue gate. READY.json requires all 300 variants to pass.'
& $python -B -u (Join-Path $projectRoot 'tools\external_study\variant_vm_build.py') --prepared $prepared --out $output
if ($LASTEXITCODE -ne 0) { throw "Not qualified; inspect retained logs in $output. Do not launch research episodes." }
Write-Host "Qualification finished: $output\READY.json. Behavioural cue effectiveness remains untested."
