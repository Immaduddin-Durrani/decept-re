# User-run publication only. Uploads release assets separately from Git history.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Push-Location $projectRoot
try {
    $index=Get-Content -LiteralPath 'portable\tier1_windows\DOWNLOADS.json' -Raw | ConvertFrom-Json
    $distribution=Join-Path $projectRoot 'data\portable-windows\distribution\emh30x1-v1'
    $assets=Join-Path $distribution $index.public.name
    $controls=Join-Path $distribution $index.team_only.name
    if((Get-FileHash -LiteralPath $assets -Algorithm SHA256).Hash.ToLowerInvariant() -ne $index.public.sha256){throw 'Asset archive checksum differs.'}
    if((Get-FileHash -LiteralPath $controls -Algorithm SHA256).Hash.ToLowerInvariant() -ne $index.team_only.sha256){throw 'Control archive checksum differs.'}
    if((git branch --show-current) -ne 'main'){throw 'This publication command expects your main branch; no branch was changed.'}
    if(@(git diff --cached --name-only).Count){throw 'Other staged work exists. Unstage/review it first; nothing published.'}
    $gh=Get-Command gh -ErrorAction SilentlyContinue
    if(-not $gh){
        winget install --id GitHub.cli --exact --source winget --accept-package-agreements --accept-source-agreements
        if($LASTEXITCODE -ne 0){throw 'Install GitHub CLI and run this command again.'}
        $ghPath=Join-Path $env:ProgramFiles 'GitHub CLI\gh.exe'
        if(-not(Test-Path -LiteralPath $ghPath)){throw 'Reopen PowerShell after GitHub CLI installation, then rerun.'}
    } else {$ghPath=$gh.Source}
    & $ghPath auth status --hostname github.com
    if($LASTEXITCODE -ne 0){
        & $ghPath auth login --hostname github.com --git-protocol https --web
        if($LASTEXITCODE -ne 0){throw 'GitHub login failed; nothing published.'}
    }
    $visibility=& $ghPath repo view Immaduddin-Durrani/decept-re --json isPrivate --jq '.isPrivate'
    if($LASTEXITCODE -ne 0 -or $visibility -ne 'true'){throw 'Expected private repository; refusing to publish team-only controls elsewhere.'}
    $paths=@('portable','scripts/setup_tier1_windows.ps1','scripts/qualify_tier1_windows.ps1','scripts/run_tier1_windows.ps1','scripts/publish_tier1_windows.ps1','scripts/split_tier1_60_40.py','tests/test_tier1_team_split.py','tests/test_tier1_windows_portable.py')
    git add -- @paths
    if($LASTEXITCODE -ne 0){throw 'Could not stage portable files.'}
    if(@(git diff --cached --name-only).Count){
        git commit -m 'Add self-contained shared Windows Tier 1 setup'
        if($LASTEXITCODE -ne 0){throw 'Commit failed; nothing pushed.'}
    }
    git push origin main
    if($LASTEXITCODE -ne 0){throw 'Push failed; no force push attempted. Resolve remote changes before retrying.'}
    # PowerShell5 treats native stderr as a terminating error under Stop, even
    # when redirected. Listing releases succeeds with [] when none exist.
    $releaseList=& $ghPath release list --repo Immaduddin-Durrani/decept-re --limit 100 --json tagName
    if($LASTEXITCODE -ne 0){throw 'Could not check existing releases; nothing uploaded.'}
    $existingReleases=@(($releaseList -join "`n") | ConvertFrom-Json)
    if(@($existingReleases | Where-Object {$_.tagName -eq 'tier1-windows-assets-v1'}).Count){throw 'Release already exists; preserve it and review before uploading any replacement.'}
    Write-Host 'Uploading roughly1.18GiB to a private GitHub Release, outside Git history. No study runs will launch.'
    & $ghPath release create tier1-windows-assets-v1 $assets $controls --repo Immaduddin-Durrani/decept-re --target main --title 'Shared Windows Tier 1 study assets v1' --notes 'Prepared 30-program/900-assignment/24-turn study assets for the separate portable Windows entry point. No QEMU, Python installation, installed libraries, model weights, API keys, snapshots or results. Follow portable/tier1_windows/README.md; each PC must pass its own qualification before episodes.'
    if($LASTEXITCODE -ne 0){throw 'Release upload failed; code may already be pushed. Preserve the release state and review before retrying.'}
    Write-Host 'Published. Teammates can clone main and follow portable/tier1_windows/README.md.'
} finally {Pop-Location}
