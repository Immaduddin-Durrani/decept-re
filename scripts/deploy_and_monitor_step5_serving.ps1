param([string]$Plan='D:\Comsec\Project\data\tier0-step5-serving\plans\step5-v1\PLAN.json',[string]$Output,[string]$ContinueFrom,[switch]$NoWatch)
$ErrorActionPreference='Stop'
$planPath=(Resolve-Path -LiteralPath $Plan).Path
$p=Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
$allowed=Join-Path $p.inputs 'data\tier0-step5-serving\runs'
if (Test-Path -LiteralPath (Join-Path $allowed 'ALLOWANCE.json')) {
    if (-not $ContinueFrom -or -not $p.continuation -or [IO.Path]::GetFullPath($ContinueFrom) -ne $p.continuation.previous) { throw 'Original allowance requires explicit matching reviewed continuation.' }
} elseif ($ContinueFrom -or $p.continuation) { throw 'Missing original allowance.' }
if (-not $Output) { $Output=Join-Path $allowed ([guid]::NewGuid().ToString('N')) }
$out=[IO.Path]::GetFullPath($Output)
if (-not $out.StartsWith([IO.Path]::GetFullPath($allowed)+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Invalid output root' }
if (Test-Path -LiteralPath $out) { throw 'Output already exists' }
New-Item -ItemType Directory -Path $out | Out-Null
$python=Join-Path $p.inputs '.venv\Scripts\python.exe'
$runner=Join-Path $p.inputs 'tools\route_screen\step5_serving.py'
$argsList=@('-B','-u',('"'+$runner+'"'),'--run','--root',('"'+$p.code_root+'"'),'--inputs',('"'+$p.inputs+'"'),'--plan',('"'+$planPath+'"'),'--output',('"'+$out+'"'))
if ($ContinueFrom) { $argsList+=@('--continue-from',('"'+[IO.Path]::GetFullPath($ContinueFrom)+'"')) }
$process=Start-Process -FilePath $python -ArgumentList $argsList -WorkingDirectory $p.inputs -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'SUPERVISOR_STDERR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Started Step5 serving validation, PID $($process.Id)."
if ($ContinueFrom) { Write-Host 'Reusing both passed probes; only the unstarted episode resumes. Original elapsed/API/token spending carried forward.' }
Write-Host 'Original Step5 allowance:30min/30requests/300000reported-plus-reserved tokens. Earlier Super/GLM results/budgets unchanged.'
Write-Host "Output: $out"
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_step5_serving.ps1') -Output $out }
