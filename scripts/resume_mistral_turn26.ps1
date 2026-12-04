$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$tool=Join-Path $projectRoot 'tools\route_screen\mistral_turn26.py'
$run=Join-Path $projectRoot 'data\pilot-harder\capability-v1\run-mistral-turn26-stream900'
& $python -B $tool --check
if ($LASTEXITCODE -ne 0) { throw 'Diagnostic validation failed; nothing launched.' }
if (Test-Path -LiteralPath (Join-Path $run 'LAUNCH_CLAIM')) { throw 'Continuation already attempted; review before further work.' }
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'A guest is active; wait for it to stop.' }
$phrase='AUTHORIZE MISTRAL TURN26 4.00H'
Write-Host 'Continue completed turn25 at turn26, stopping by turn30. Streaming 180/60/900 s; backup once after timeout. Prior spending retained; fresh VM.'
Write-Host 'Up to 4 launch hours, with about 64 minutes of original episode time remaining. Earlier results stay unchanged.'
$typed=Read-Host "Type $phrase"
if ($typed -ne $phrase) { throw 'Confirmation did not match; nothing started.' }
$arguments=@('-B','-u',('"'+$tool+'"'),'--run','--hours','4','--confirm',('"'+$typed+'"'))
$supervisor=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $run 'SUPERVISOR.log') -RedirectStandardError (Join-Path $run 'SUPERVISOR_ERROR.log')
Write-Host "Supervisor PID $($supervisor.Id). Closing the viewer stops nothing."
Start-Sleep -Seconds 3
& $python -B -u (Join-Path $projectRoot 'tools\route_screen\tier1_view.py') --dir $run
