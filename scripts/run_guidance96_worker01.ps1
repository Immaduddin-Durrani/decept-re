param([ValidateRange(4,24)][double]$Hours=24,[ValidateSet('auto','portable','original')][string]$Mode='auto',[switch]$Run,[switch]$PrimaryOnly)
& (Join-Path $PSScriptRoot 'run_guidance96.ps1') -Worker 'worker-01' -Hours $Hours -Mode $Mode -Run:$Run -PrimaryOnly:$PrimaryOnly
