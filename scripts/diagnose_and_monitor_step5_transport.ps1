param()
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Write-Host 'Step5-only diagnostic; calibration stays paused. No VM or study task is launched.'
Write-Host 'Two neutral requests: nonstreaming then streaming; matched prompt token count, generation8192, temp1/top_p0.95.'
Write-Host 'Each request <=360s; overall <=13min after offline preparation; no retries. Shared3s pacing.'
Write-Host 'Separate allowance:2requests,40960reported/reserved tokens. Historical calibration spending stays unchanged.'
Write-Host 'Progress appears here every30s; results are saved under data\step5-transport-diagnostic-20261020\runs.'
Write-Host 'Keep this window open until Report is printed. Repeating the command shows the existing report; it does not rerun.'
& (Join-Path $projectRoot '.venv\Scripts\python.exe') -B -u (Join-Path $PSScriptRoot 'diagnose_step5_transport.py') --run
if ($LASTEXITCODE -ne 0) { throw 'Diagnostic stopped. Preserve the printed output/report; do not relaunch calibration.' }
