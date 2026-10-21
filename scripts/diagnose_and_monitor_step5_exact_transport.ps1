param()
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
Write-Host 'Exact failed Step5 request diagnostic. Calibration stays paused; no VM or tool command runs.'
Write-Host 'Two requests only: nonstreaming then streaming. Original 9797-token conversation and all generation settings preserved; only stream changes.'
Write-Host 'Each request <=360s; overall <=13min after preparation; no retries. Shared3s pacing.'
Write-Host 'Separate allowance:2requests,40960reported/reserved tokens. Calibration budget and results stay unchanged.'
Write-Host 'Progress every30s, including headers and first generated token. Keep this window open until Report appears.'
Write-Host 'Repeating this command shows the existing report; it does not resend requests.'
& (Join-Path $projectRoot '.venv\Scripts\python.exe') -B -u (Join-Path $PSScriptRoot 'diagnose_step5_exact_transport.py') --run
if ($LASTEXITCODE -ne 0) { throw 'Diagnostic stopped. Preserve the report; calibration remains paused.' }
