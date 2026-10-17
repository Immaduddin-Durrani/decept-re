param(
    [string]$CodeRoot = 'D:\Orca\home\workspaces\Project\Comsec-Project',
    [string]$InputsRoot = 'D:\Comsec\Project',
    [string]$Output,
    [string]$ContinueFrom,
    [string]$ContinuationReview
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $CodeRoot).Path
$inputs = (Resolve-Path -LiteralPath $InputsRoot).Path
$python = Join-Path $inputs '.venv\Scripts\python.exe'
$runner = Join-Path $inputs 'tools\route_screen\screen_runner.py'
$watcher = Join-Path $PSScriptRoot 'watch_tier0_route_screen.ps1'
foreach ($required in @($python, $runner, $watcher, (Join-Path $inputs 'tools\route_screen\screen_composition.py'))) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Missing required file: $required" }
}
$allowed = [IO.Path]::GetFullPath((Join-Path $inputs 'data\tier0-route-screen'))
if (Test-Path -LiteralPath (Join-Path $allowed 'ALLOWANCE.json')) {
    if (-not $ContinueFrom) {
        throw 'A screening allowance already exists. Supply the reviewed -ContinueFrom path; do not reset it.'
    }
} elseif ($ContinueFrom) {
    throw 'A continuation requires the original screening allowance.'
}
if ($ContinueFrom) {
    $ContinueFrom = (Resolve-Path -LiteralPath $ContinueFrom).Path
    if (-not $ContinuationReview) {
        $ContinuationReview = Join-Path $inputs 'data\tier0-route-screen-diagnostics-20261017\CONTINUATION_REVIEW.json'
    }
    $ContinuationReview = (Resolve-Path -LiteralPath $ContinuationReview).Path
} elseif ($ContinuationReview) {
    throw 'ContinuationReview requires ContinueFrom.'
}
if (-not $Output) { $Output = Join-Path $allowed ([guid]::NewGuid().ToString('N')) }
$out = [IO.Path]::GetFullPath($Output)
if (-not $out.StartsWith($allowed + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Output must be a new named folder under data\tier0-route-screen.'
}
if (Test-Path -LiteralPath $out) { throw 'Output already exists. Never reset launch guards; use a fresh output folder.' }
$existingVMs = @(Get-Process -Name 'qemu-system-x86_64' -ErrorAction SilentlyContinue | Where-Object { try { -not $_.HasExited } catch { $true } })
if ($existingVMs.Count) { throw 'A QEMU VM is already active. Preserve it; wait before starting sequential screening.' }
New-Item -ItemType Directory -Path $out | Out-Null
$arguments = @('-B', '-u', ('"' + $runner + '"'), '--run', '--root', ('"' + $root + '"'),
    '--inputs', ('"' + $inputs + '"'), '--output', ('"' + $out + '"'))
if ($ContinueFrom) {
    $arguments += @('--continue-from', ('"' + $ContinueFrom + '"'),
        '--continuation-review', ('"' + $ContinuationReview + '"'))
}
$process = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $inputs `
    -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') `
    -RedirectStandardError (Join-Path $out 'SUPERVISOR_STDERR.log')
@{pid=$process.Id; start_time=$process.StartTime.ToUniversalTime().ToString('o'); output=$out;
    cap_seconds=10800; model_requests=0; previous_budget_reset=$false} |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Started route screening, PID $($process.Id)."
if ($ContinueFrom) {
    Write-Host 'Reviewed continuation within the ORIGINAL screening 3-hour cap; prior spending and repair charge carried forward.'
} else {
    Write-Host 'Estimated runtime: 1h 10m-3h; separate 3-hour hard cap.'
}
Write-Host 'Heavy concurrency: 1. Zero API/model calls. Viewer follows below.'
Write-Host "Output: $out"
& $watcher -Output $out
