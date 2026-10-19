param(
    [ValidateSet('build','integration')][string]$Phase = 'build',
    [string]$Plan,
    [switch]$NoWatch
)
$ErrorActionPreference = 'Stop'
$inputsRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if (-not $Plan) { $Plan = Join-Path $inputsRoot "data\tier0-revised-cues\plans\$Phase-v2\PLAN.json" }
$planPath = (Resolve-Path -LiteralPath $Plan).Path
$metadata = Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
if ($metadata.version -ne 'revised-cue-validation-v2' -or $metadata.phase -ne $Phase -or $metadata.inputs -ne $inputsRoot) { throw 'Wrong plan, phase or inputs root.' }
$allowed = Join-Path $inputsRoot "data\tier0-revised-cues\$Phase\runs"
if (Test-Path -LiteralPath (Join-Path $allowed 'ALLOWANCE.json')) { throw 'This phase already claimed its allowance. Preserve results; a reviewed continuation is required.' }
$vms = @(Get-Process -Name 'qemu-system-x86_64' -ErrorAction SilentlyContinue | Where-Object { try { -not $_.HasExited } catch { $true } })
if ($vms.Count) { throw 'A guest is active; preserve it.' }
$out = Join-Path $allowed ([guid]::NewGuid().ToString('N'))
$python = Join-Path $inputsRoot '.venv\Scripts\python.exe'
$runner = Join-Path $inputsRoot 'tools\route_screen\revised_validation.py'
New-Item -ItemType Directory -Path $out | Out-Null
$arguments = @('-B','-u',('"'+$runner+'"'),'--run','--inputs',('"'+$inputsRoot+'"'),'--root',('"'+$metadata.code_root+'"'),'--plan',('"'+$planPath+'"'),'--output',('"'+$out+'"'))
$process = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $inputsRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'SUPERVISOR_STDERR.log')
@{pid=$process.Id; start_time=$process.StartTime.ToUniversalTime().ToString('o'); output=$out} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Started revised-cue $Phase checks, PID $($process.Id)."
Write-Host "Output: $out"
Write-Host "Hard cap: $($metadata.config.budget_seconds) seconds, including 180 seconds export reserve. Zero model/API calls."
if ($Phase -eq 'build') { Write-Host 'Estimate: 5-20 minutes. Generates fresh review packets; integration remains review-gated.' }
else { Write-Host 'Estimate: 30-120 minutes. 100 scripted cases; not model eligibility or a Tier 1 run.' }
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_revised_cues.ps1') -Output $out }
