param(
    [string]$Plan = 'D:\Comsec\Project\data\tier0-candidate-integration\plans\candidate-v1\PLAN.json',
    [string]$Output,
    [string]$ContinueFrom
)
$ErrorActionPreference = 'Stop'
$planPath = (Resolve-Path -LiteralPath $Plan).Path
$metadata = Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
$inputs = $metadata.inputs
$root = $metadata.code_root
$allowed = [IO.Path]::GetFullPath((Join-Path $inputs 'data\tier0-candidate-integration\runs'))
if (Test-Path -LiteralPath (Join-Path $allowed 'ALLOWANCE.json')) { if (-not $ContinueFrom) { throw 'Existing allowance: supply matching reviewed -Plan and -ContinueFrom; never reset.' } } elseif ($ContinueFrom) { throw 'Original allowance missing.' }
if (-not $Output) { $Output = Join-Path $allowed ([guid]::NewGuid().ToString('N')) }
$out = [IO.Path]::GetFullPath($Output)
if (-not $out.StartsWith($allowed + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Output must be a new named folder under candidate integration runs.' }
if (Test-Path -LiteralPath $out) { throw 'Output already exists; never reset launch guards.' }
$vms = @(Get-Process -Name 'qemu-system-x86_64' -ErrorAction SilentlyContinue | Where-Object { try { -not $_.HasExited } catch { $true } })
if ($vms.Count) { throw 'A VM is active; preserve it and wait.' }
$python = Join-Path $inputs '.venv\Scripts\python.exe'
$runner = Join-Path $inputs 'tools\route_screen\candidate_integration.py'
$watcher = Join-Path $PSScriptRoot 'watch_tier0_candidate_integration.ps1'
foreach ($path in @($python,$runner,$watcher)) { if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing required file: $path" } }
New-Item -ItemType Directory -Path $out | Out-Null
$arguments = @('-B','-u',('"'+$runner+'"'),'--run','--root',('"'+$root+'"'),'--inputs',('"'+$inputs+'"'),'--output',('"'+$out+'"'),'--plan',('"'+$planPath+'"'))
if ($ContinueFrom) { $arguments += @('--continue-from',('"'+(Resolve-Path -LiteralPath $ContinueFrom).Path+'"')) }
$process = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $inputs -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'SUPERVISOR_STDERR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Started candidate route qualification, PID $($process.Id)."
Write-Host '100 NEW scripted episodes; frozen v1 clues only. Zero API/model calls. Tier 1 remains unfrozen.'
if ($ContinueFrom) { Write-Host 'Reviewed continuation: prior spending and diagnostic charge carried forward within ORIGINAL 3-hour cap.' } else { Write-Host 'Estimated runtime: 1.5-3 hours; separate 3-hour hard cap. Prior budgets/results unchanged.' }
Write-Host 'One episode at a time; live scoring uses a fresh 4 GiB analysis + 1 GiB pristine oracle pair. Memory headroom is checked.'
Write-Host "Output: $out"
& $watcher -Output $out
