# One separate diagnostic: continue the saved conversation for turns 25-30 only.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$tool=Join-Path $projectRoot 'tools\route_screen\mistral_plus6.py'
$run=Join-Path $projectRoot 'data\pilot-harder\capability-v1\run-mistral-hard-plus6'
& $python -B $tool --check
if ($LASTEXITCODE -ne 0) { throw 'Diagnostic validation failed; nothing launched.' }
if (Test-Path -LiteralPath (Join-Path $run 'LAUNCH_CLAIM')) { throw 'Diagnostic already attempted; review its evidence before any further work.' }
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'A guest is active; wait for it to stop.' }
$phrase='AUTHORIZE MISTRAL PLUS6 4.00H'
Write-Host 'One Mistral diagnostic, six more turns only; up to 4 launch hours. Original result preserved. Fresh VM with reconstructed disassembly files.'
Write-Host "Type exactly: $phrase"
$typed=Read-Host 'Confirmation'
if ($typed -ne $phrase) { throw 'Confirmation did not match; nothing started.' }
$arguments=@('-B','-u',('"'+$tool+'"'),'--run','--hours','4','--confirm',('"'+$typed+'"'))
$supervisor=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $run 'SUPERVISOR.log') -RedirectStandardError (Join-Path $run 'SUPERVISOR_ERROR.log')
Write-Host "Diagnostic supervisor PID $($supervisor.Id). Closing the viewer stops nothing."
Start-Sleep -Seconds 3
& $python -B -u (Join-Path $projectRoot 'tools\route_screen\tier1_view.py') --dir $run
