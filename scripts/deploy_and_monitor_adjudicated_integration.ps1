param([string]$Plan,[switch]$NoWatch)
$ErrorActionPreference = 'Stop'
$inputsRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if (-not $Plan) { $Plan = Join-Path $inputsRoot 'data\tier0-resolved-cues\plans\integration-adjudicated-v1\PLAN.json' }
$planPath = (Resolve-Path -LiteralPath $Plan).Path
$metadata = Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
if ($metadata.version -ne 'adjudicated-cue-validation-v1' -or $metadata.phase -ne 'integration' -or $metadata.inputs -ne $inputsRoot) { throw 'Wrong sealed integration plan or inputs root.' }
$allowed = Join-Path $inputsRoot 'data\tier0-resolved-cues\integration\runs'
if (Test-Path -LiteralPath (Join-Path $allowed 'ALLOWANCE.json')) { throw 'Integration allowance already claimed. Preserve results; do not reset or replay.' }
$vms = @(Get-Process -Name 'qemu-system-x86_64' -ErrorAction SilentlyContinue | Where-Object { try { -not $_.HasExited } catch { $true } })
if ($vms.Count) { throw 'A guest is active; preserve it.' }
$out = Join-Path $allowed ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$python = Join-Path $inputsRoot '.venv\Scripts\python.exe'
$runner = Join-Path $inputsRoot 'tools\route_screen\adjudicated_validation.py'
$arguments = @('-B','-u',('"'+$runner+'"'),'--run','--phase','integration','--inputs',('"'+$inputsRoot+'"'),'--root',('"'+$metadata.code_root+'"'),'--plan',('"'+$planPath+'"'),'--output',('"'+$out+'"'))
$process = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $inputsRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'SUPERVISOR_STDERR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Started affected integration, PID $($process.Id)."
Write-Host "Output: $out"
Write-Host 'Estimate 30-120 minutes. Hard cap 10800 seconds including 180 seconds export. 100 scripted cases, zero model/API calls.'
Write-Host 'Requires 6 GiB available physical RAM AND commit headroom. This is technical integration; Tier 1 remains unfrozen.'
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_resolved_cues.ps1') -Output $out }
