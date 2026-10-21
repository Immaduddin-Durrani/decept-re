param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$diagnosticRoot=Join-Path $projectRoot 'data\post60-format-diagnostics\v1'
New-Item -ItemType Directory -Force -Path $diagnosticRoot | Out-Null
$launchLock=[IO.File]::Open((Join-Path $diagnosticRoot 'LAUNCH.lock'),[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
try {
    $claimPath=Join-Path $diagnosticRoot 'CLEAN_ALLOWANCE.json'
    $processPath=Join-Path $diagnosticRoot 'LAUNCH_PROCESS.json'
    $out=$null
    if (Test-Path -LiteralPath $claimPath) {
        $claim=Get-Content -LiteralPath $claimPath -Raw | ConvertFrom-Json
        $out=$claim.owner_output
        Write-Host "Diagnostic allowance already claimed ($($claim.status)); monitoring only. No replay."
    } elseif (Test-Path -LiteralPath $processPath) {
        $prior=Get-Content -LiteralPath $processPath -Raw | ConvertFrom-Json
        $out=$prior.output
        Write-Host 'Existing diagnostic launch found; monitoring only. Inspect its summary before any continuation.'
    } else {
        $original=Join-Path $projectRoot 'data\tier0-budget-calibration\v1\CLEAN_ALLOWANCE.json'
        $old=Get-Content -LiteralPath $original -Raw | ConvertFrom-Json
        if ($old.status -ne 'completed') { throw 'Original 60 episodes are not terminal; preserve the existing run.' }
        if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'Another guest is active; preserve it.' }
        & (Join-Path $PSScriptRoot 'prepare_post60_format_diagnostics.ps1')
        Write-Host 'Separate diagnostics: original episodes 3, 42, 56, 57, plus related legacy empty-final episode 23. Each starts fresh at turn 1.'
        Write-Host 'Same binaries, seeds, prompts, generation settings and VM parking. Original 60 results and remaining allowance stay unchanged.'
        Write-Host 'Corrections share the existing 48 turns / 10800 seconds / 1.1M tokens / 3 submissions per episode. No separate two-correction cutoff.'
        Write-Host '540s per request attempt; up to 3 transient provider retries (4 attempts total), within those budgets. Step5 streams; others retain their transport.'
        Write-Host 'Separate maximum allowance: 20 hours / 984 request attempts / 6M reported plus unknown-reserved tokens. These are caps, not expected usage.'
        Write-Host 'Tier1/Cues stay paused. Repeating this command monitors this launch; it never starts another copy.'
        $runs=Join-Path $diagnosticRoot 'runs'
        New-Item -ItemType Directory -Force -Path $runs | Out-Null
        $out=Join-Path $runs ([guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Path $out | Out-Null
        $python=Join-Path $projectRoot '.venv\Scripts\python.exe'
        $runner=Join-Path $projectRoot 'tools\route_screen\post60_format_runtime.py'
        $arguments=@('-B','-u',('"'+$runner+'"'),'--phase','Clean','--output',('"'+$out+'"'))
        $process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'RUNNER_ERROR.log')
        $metadata=@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out;phase='Clean'}
        $metadata | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
        $metadata | ConvertTo-Json | Set-Content -LiteralPath $processPath -Encoding UTF8
        Write-Host "Diagnostic supervisor started, PID $($process.Id). Output: $out"
    }
} finally { $launchLock.Dispose() }
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_post60_format_diagnostics.ps1') -Output $out }
else { Write-Host "Output: $out" }
