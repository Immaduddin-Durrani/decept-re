[CmdletBinding()]
param([switch]$CheckOnly)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))

function Invoke-ProjectGit {
    param([Parameter(ValueFromRemainingArguments=$true)][string[]]$GitArguments)
    $result=& git -C $projectRoot @GitArguments
    if ($LASTEXITCODE -ne 0) { throw "Git failed: $($GitArguments[0]). Stop and preserve local files." }
    return $result
}

$branch=Invoke-ProjectGit branch --show-current
if ($branch -ne 'main') { throw 'Expected existing main branch; no automatic branch switching.' }
if (@(Invoke-ProjectGit diff --cached --name-only).Count) { throw 'Index already has staged work; review it before publishing.' }
$architecture="PROMPTS (DON'T DELETE)/architecture.txt"
$candidates=@(Invoke-ProjectGit ls-files --others --exclude-standard -- configs/experiment docs scripts tests tools)
if (@(Invoke-ProjectGit diff --name-only -- $architecture).Count) { $candidates+=,$architecture }
$candidates=@($candidates | Sort-Object -Unique)
if (-not $candidates.Count) { throw 'No new reviewed source or handoff changes to publish.' }
$totalBytes=0L
foreach ($name in $candidates) {
    if ($name -ne $architecture -and ($name -notmatch '^(configs/experiment/|docs/|scripts/|tests/|tools/)' -or $name -notmatch '\.(py|ps1|md|json)$')) {
        throw "Unapproved source path: $name"
    }
    $absolute=[IO.Path]::GetFullPath((Join-Path $projectRoot $name))
    if (-not $absolute.StartsWith($projectRoot+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Path outside project.' }
    $item=Get-Item -LiteralPath $absolute
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Linked or non-file path rejected.' }
    if ($item.Length -gt 1MB) { throw "File exceeds 1 MiB publish limit: $name" }
    $totalBytes+=$item.Length
    $text=[IO.File]::ReadAllText($absolute)
    foreach ($match in [regex]::Matches($text,'(?<![A-Za-z0-9])(?:nvapi-|sk-)[A-Za-z0-9_-]{20,}')) {
        if ($match.Value -notmatch '(?i)test|example|fixture|fake|placeholder') { throw "Possible credential in $name; inspect locally before publishing." }
    }
}
if ($totalBytes -gt 10MB) { throw 'Source batch exceeds 10 MiB; review before publishing.' }
Write-Host ("Reviewed source candidates: {0} files, {1:N2} MiB total; maximum 1 MiB per file." -f $candidates.Count,($totalBytes/1MB))
Write-Host 'Run data, VM images, archives, caches, credentials and PDFs are excluded.'
if ($CheckOnly) { Write-Host 'Check only: no staging, commit or push.'; return }

Invoke-ProjectGit --literal-pathspecs add -- @candidates
$staged=@(Invoke-ProjectGit diff --cached --name-only)
if (@(Compare-Object $candidates $staged).Count) { throw 'Staged file list differs from reviewed candidates; do not commit.' }
$stagedBytes=0L
foreach ($name in $staged) {
    $bytes=[long](Invoke-ProjectGit cat-file -s (':'+$name))
    if ($bytes -gt 1MB) { throw "Staged blob exceeds 1 MiB: $name" }
    $stagedBytes+=$bytes
}
if ($stagedBytes -gt 10MB) { throw 'Staged blobs exceed 10 MiB.' }
Invoke-ProjectGit commit -m 'Record calibration protocols and temporary session handoff'
Invoke-ProjectGit push origin main
$commit=Invoke-ProjectGit rev-parse HEAD
$receiptPath=Join-Path $projectRoot 'data\storage-audit\source-publication-20261020.json'
[IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($receiptPath)) | Out-Null
@{status='pushed';commit=$commit;branch='main';files=$staged;bytes=$stagedBytes;data_uploaded=$false;cleanup_started=$false} |
    ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $receiptPath -Encoding UTF8
Write-Host "Pushed main: $commit. Source-only publication receipt: $receiptPath"
Write-Host 'The next requested step is the protected project-storage audit; no cleanup has run here.'
