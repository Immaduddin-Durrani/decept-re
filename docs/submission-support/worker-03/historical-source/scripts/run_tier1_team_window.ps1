param([Parameter(Mandatory=$true)][ValidateSet('worker-01','worker-02','worker-03')][string]$Worker,[ValidateRange(4,24)][double]$Hours=12,[switch]$Original,[switch]$ReuseVerifiedGates,[switch]$ReviewedInterruption,[switch]$ReviewedMistralStream,[switch]$ReviewedReboot,[switch]$ReviewedReboot2,[switch]$ReviewedDns,[switch]$ReviewedDisconnect,[switch]$ReviewedForceStop,[switch]$ReviewedShutdown,[switch]$ReviewedRequest23)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=if($Original){Join-Path $projectRoot '.venv\Scripts\python.exe'}else{Join-Path $projectRoot 'data\portable-windows\venv\Scripts\python.exe'}
$assignment=Join-Path $projectRoot "portable\tier1_windows\allocations\team-50-15-35-v1\$Worker.json"
if(-not(Test-Path -LiteralPath $python)){throw 'Run setup_tier1_windows.ps1 first (Original uses existing .venv).'}
$expected=('AUTHORIZE TEAM WINDOW {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
Write-Host 'Activated50/15/35ownership only. Completed results skipped;paused/deferred work resumes first;uncertain interruptions require reviewed recovery. No study limits change.'
$typed=(Read-Host "Type $expected").Trim().ToUpperInvariant()
if($typed -cne $expected){throw 'Confirmation mismatch;no workload launched.'}
Push-Location $projectRoot
try {
 $taskArgs=@('-B','-u','-m','portable.tier1_windows.team_worker','--run','--assignment',$assignment,'--hours',"$Hours",'--confirm',$expected)
 if($Original){$taskArgs+='--original'}
 if($ReuseVerifiedGates){$taskArgs+='--reuse-verified-gates'}
 if($ReviewedInterruption){$taskArgs+='--reviewed-interruption'}
 if($ReviewedMistralStream){$taskArgs+='--reviewed-mistral-stream'}
 if($ReviewedReboot){$taskArgs+='--reviewed-reboot'}
 if($ReviewedReboot2){$taskArgs+='--reviewed-reboot2'}
 if($ReviewedDns){$taskArgs+='--reviewed-dns'}
 if($ReviewedRequest23){$taskArgs+='--reviewed-request23'}
 if($ReviewedShutdown){$taskArgs+='--reviewed-shutdown'}
 if($ReviewedForceStop){$taskArgs+='--reviewed-force-stop'}
 if($ReviewedDisconnect){$taskArgs+='--reviewed-disconnect'}
 & $python @taskArgs
 if($LASTEXITCODE -ne 0){throw 'Worker halted;preserve evidence. Do not replay completed/interrupted episodes.'}
} finally {Pop-Location}
