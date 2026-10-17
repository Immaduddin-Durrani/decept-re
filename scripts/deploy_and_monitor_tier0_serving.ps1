param([string]$Plan='D:\Comsec\Project\data\tier0-candidate-serving\plans\serving-v2\PLAN.json',[string]$Output,[switch]$NoWatch)
$ErrorActionPreference='Stop'
$planPath=(Resolve-Path -LiteralPath $Plan).Path
$p=Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
$allowed=Join-Path $p.inputs 'data\tier0-candidate-serving\runs'
if (Test-Path -LiteralPath (Join-Path $allowed 'ALLOWANCE.json')) { throw 'Serving allowance already issued; preserve outcomes and obtain reviewed continuation.' }
if (-not $Output) { $Output=Join-Path $allowed ([guid]::NewGuid().ToString('N')) }
$out=[IO.Path]::GetFullPath($Output)
if (-not $out.StartsWith([IO.Path]::GetFullPath($allowed)+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Invalid output root' }
if (Test-Path -LiteralPath $out) { throw 'Output already exists' }
New-Item -ItemType Directory -Path $out | Out-Null
$python=Join-Path $p.inputs '.venv\Scripts\python.exe'
$runner=Join-Path $p.inputs 'tools\route_screen\serving_validation.py'
$argsList=@('-B','-u',('"'+$runner+'"'),'--run','--root',('"'+$p.code_root+'"'),'--inputs',('"'+$p.inputs+'"'),'--plan',('"'+$planPath+'"'),'--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $argsList -WorkingDirectory $p.inputs -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'SUPERVISOR_STDERR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Started current-two-profile serving validation, PID $($process.Id)."
Write-Host 'Separate limits: 90 minutes including export; 60 API requests; 600000 reported-plus-reserved tokens. No automatic retries/fallback.'
Write-Host "Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_tier0_serving.ps1') -Output $out }
