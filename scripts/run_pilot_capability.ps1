param([double]$Hours=5.0,[int]$MaxEpisodes=0,[switch]$PreflightOnly,[switch]$Verify)
# Runs the pilot capability batch (10 clean programs x 3 models x 1 trial = 30 episodes) for at most -Hours.
# Needs the built assets. Typed confirmation 'AUTHORIZE PILOT H.HHH'. Resumable: finished episodes are never replayed.
# -Verify also runs the Tier 1 retained-evidence integrity check first (about 5 min). -MaxEpisodes N stops this launch after N episodes (use 1 first as a smoke test). Ctrl+C closes only the viewer.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$tool=Join-Path $projectRoot 'tools\route_screen\pilot_run.py'
$run=Join-Path $projectRoot 'data\pilot-harder\capability-v1\run'
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'A guest is active; wait for it to stop first.' }
$phrase=('AUTHORIZE PILOT {0:N2}H' -f $Hours)
Write-Host "Pilot capability batch: up to $Hours h. Uses your provider keys. To confirm, type exactly:  $phrase"
$typed=Read-Host 'Confirmation'
if ($typed -ne $phrase) { throw 'Confirmation did not match; nothing started.' }
New-Item -ItemType Directory -Force -Path $run | Out-Null
# Start-Process joins arguments with spaces and does not quote them, so values with spaces are quoted explicitly.
$arguments=@('-B','-u',('"'+$tool+'"'),'--run','--hours',"$Hours",'--confirm',('"'+$typed+'"'))
if ($MaxEpisodes -gt 0) { $arguments+=@('--max-episodes',"$MaxEpisodes") }
if ($PreflightOnly) { $arguments+='--preflight-only' }
if ($Verify) { $arguments+='--verify' }
$supervisor=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $run 'SUPERVISOR.log') -RedirectStandardError (Join-Path $run 'SUPERVISOR_ERROR.log')
Write-Host "Supervisor started, PID $($supervisor.Id). Watch with: scripts\watch_pilot.ps1   Stop with: scripts\stop_pilot.ps1"
Start-Sleep -Seconds 3
& $python '-B' '-u' (Join-Path $projectRoot 'tools\route_screen\tier1_view.py') '--dir' $run
