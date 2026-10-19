param([switch]$Preview,[switch]$NoWatch)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$runner=Join-Path $projectRoot 'tools\route_screen\tcg_snapshot_diagnostic.py'
$homePath=Join-Path $projectRoot 'data\tcg-snapshot-diagnostic\v1'
if ($Preview) { & $python -B $runner; exit $LASTEXITCODE }
$claimPath=Join-Path $homePath 'ALLOWANCE.json'
if (Test-Path -LiteralPath $claimPath) {
    $claim=Get-Content -LiteralPath $claimPath -Raw | ConvertFrom-Json
    Write-Host "Diagnostic already claimed ($($claim.status)); no automatic repeat."
    if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $claim.output }
    else { Write-Host "Saved output: $($claim.output)" }
    return
}
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'Another VM is active. Preserve it and wait.' }
if (-not (Test-Path -LiteralPath (Join-Path $homePath 'PLAN.json'))) { throw 'Prepared diagnostic plan missing.' }
Write-Host 'SEPARATE TCG DIAGNOSTIC ONLY. Zero API/model calls; no calibration resume, budget change or Tier1 launch.'
Write-Host 'One live VM at a time. Same4GiB analysis/1GiB oracle sizes, TCG software emulation, snapshot/restore and S4 isolation gates.'
Write-Host '45-minute hard cap including180s export reserve. Boot600s per guest; existing240s tool cap; no retries or Java-flag changes.'
Write-Host 'Snapshot gate first, then imports/solver/Ghidra. Earlier Kaggle TCG Java instability and300-330s decompiles are recorded; timeout is not proof of incompatibility.'
Write-Host 'Requires16GiB free disk; critical256MiB/5s physical-or-commit guard retained. Original campaign ledger/pacing remain untouched.'
$out=Join-Path (Join-Path $homePath 'runs') ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $out | Out-Null
$arguments=@('-B','-u',('"'+$runner+'"'),'--run','--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'RUNNER_ERROR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "TCG diagnostic started, PID $($process.Id). Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_budget_calibration.ps1') -Output $out }
