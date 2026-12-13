param([Parameter(Mandatory=$true)][ValidateSet('immad','hamza','rtx5080')][string]$Worker,
    [ValidateSet('M1','M2','M3','M4')][string]$Milestone='M1',
    [ValidateRange(1,24)][int]$Hours=12,[switch]$Prepare,[switch]$Check,[switch]$ExportProgress,[switch]$Stop,
    [string[]]$PeerProgress=@(),[switch]$SkipPreflight,[string]$RecoverEpisode)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$homeEpisodes=Join-Path $projectRoot "data\external-episodes\qualified-v1\$Worker"
if ($Stop) {
    if (-not (Test-Path -LiteralPath $homeEpisodes)) { throw 'Worker has not been prepared.' }
    Set-Content -LiteralPath (Join-Path $homeEpisodes 'STOP_REQUESTED') -Value (Get-Date -Format o)
    Write-Host 'Safe pause requested: finish the in-flight turn, save full VM/conversation state, then stop. Relaunch the same command to resume.'
    return
}
$action='run'
if ($Prepare) { $action='prepare' } elseif ($Check) { $action='check' } elseif ($ExportProgress) { $action='export' }
if ($RecoverEpisode) { $action='recover' }
if ($action -eq 'run') {
    Write-Host "Starting user-authorized $Worker / $Milestone window ($Hours hours). This boots TCG guests and sends model requests."
    Write-Host 'Only this worker and milestone are eligible. Existing full-state pauses resume; completed episodes are skipped.'
    Write-Host "Monitor separately: .\scripts\monitor_external_episodes.ps1 -Worker $Worker"
}
$arguments=@('-B','-u',(Join-Path $projectRoot 'tools\external_study\episode_launcher.py'),$action,'--worker',$Worker,'--milestone',$Milestone,'--hours',"$Hours")
if ($SkipPreflight) { $arguments+='--skip-preflight'; Write-Host 'Additional admission probes skipped by explicit user choice; per-episode isolation and binary checks remain active.' }
if ($RecoverEpisode) { $arguments+=@('--episode',$RecoverEpisode) }
foreach ($peer in $PeerProgress) { $arguments+=@('--peer-progress',[IO.Path]::GetFullPath($peer)) }
Push-Location $projectRoot
try {
    & $python @arguments
    if ($LASTEXITCODE -ne 0) { throw 'Launcher stopped for review. Preserve all evidence; do not reset the ledger or rerun completed episodes.' }
} finally { Pop-Location }
