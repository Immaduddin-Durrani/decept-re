param([ValidateRange(4,24)][double]$Hours=12)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$homePath=Join-Path $projectRoot 'data\tier1-campaign\emh30x1-v1'
$latest=Get-ChildItem -LiteralPath (Join-Path $homePath 'runs') -Directory |
 Where-Object {Test-Path -LiteralPath (Join-Path $_.FullName 'PROCESS.json')} |
 Sort-Object {(Get-Item -LiteralPath (Join-Path $_.FullName 'PROCESS.json')).LastWriteTime} -Descending |
 Select-Object -First 1
if(-not $latest -or -not(Test-Path -LiteralPath (Join-Path $latest.FullName 'SUMMARY.json'))){throw 'Latest window has no final summary; preserve active/interrupted work and review it first.'}
$summary=Get-Content -Raw -LiteralPath (Join-Path $latest.FullName 'SUMMARY.json') | ConvertFrom-Json
$workerSummary=Get-Content -Raw -LiteralPath (Join-Path $latest.FullName 'WORKER_SUMMARY.json') | ConvertFrom-Json
$cleanup=Get-Content -Raw -LiteralPath (Join-Path $latest.FullName 'FINAL_CLEANUP.json') | ConvertFrom-Json
if($summary.status -eq 'failed' -or $summary.error -or -not $workerSummary.cleanup_passed -or -not $cleanup.passed){throw 'Latest shutdown is not verified safe; reviewed recovery required.'}
$expected=('AUTHORIZE WORKER01 TO 290 {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
Write-Host 'Original worker-01 only. Resume saved state; skip completed episodes; stop new dispatch after 290 completions or the ordinary window cutoff. Pending redistribution stays inactive.'
$typed=(Read-Host "Type $expected").Trim().ToUpperInvariant()
if($typed -cne $expected){throw 'Confirmation mismatch; nothing launched.'}
$stopPath=Join-Path $homePath 'ASSIGNED_STOP_REQUESTED'
if(Test-Path -LiteralPath $stopPath){
 $marker=Get-Content -Raw -LiteralPath $stopPath
 if($marker -cne 'User-authorized graceful stop near 290; finish current episode and retain actual totals.'){throw 'An unrelated stop request exists; preserve and review it.'}
 $retained=Join-Path $latest.FullName ('BOUNDARY_STOP_ACKNOWLEDGED-'+[guid]::NewGuid().ToString('N')+'.txt')
 Move-Item -LiteralPath $stopPath -Destination $retained
 Write-Host ('Retained acknowledged boundary stop marker: '+$retained)
}
Push-Location $projectRoot
try {
 & .\.venv\Scripts\python.exe -B -u .\scripts\run_worker01_to_290.py --run --hours $Hours --confirm $expected
 if($LASTEXITCODE -ne 0){throw 'Boundary window halted; preserve evidence and review before relaunch.'}
} finally {Pop-Location}
