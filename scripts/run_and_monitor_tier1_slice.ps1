param([Parameter(Mandatory=$true)][int]$Slice,[switch]$PreflightOnly,[switch]$NoWatch)
# Starts (or re-attaches to) ONE authorized slice. Repeating it never starts a second copy.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$campaignHome=Join-Path $projectRoot 'data\tier1-campaign\calibrated-v3'
$out=Join-Path $campaignHome ('runs\slice-{0:D3}' -f $Slice)
$authorization=Join-Path $campaignHome ('authorizations\slice-{0:D3}.json' -f $Slice)
if (-not (Test-Path -LiteralPath $authorization)) { throw "No authorization for slice $Slice. Run authorize_tier1_slice.ps1 first." }
New-Item -ItemType Directory -Force -Path $out | Out-Null
$lock=[IO.File]::Open((Join-Path $campaignHome 'LAUNCH.lock'),[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
$since=$null
try {
    $processPath=Join-Path $out 'PROCESS.json'
    $live=$false
    if (Test-Path -LiteralPath $processPath) {
        $meta=Get-Content -LiteralPath $processPath -Raw | ConvertFrom-Json
        $p=Get-Process -Id $meta.pid -ErrorAction SilentlyContinue
        if ($p -and $p.StartTime.ToUniversalTime().Ticks -eq ([datetime]$meta.start_time).ToUniversalTime().Ticks) { $live=$true; $since=$meta.launch_started }
    }
    if ($live) { Write-Host 'Slice supervisor is already running; monitoring only.' }
    else {
        if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'Another guest is active; preserve it.' }
        $since=(Get-Date).ToUniversalTime().ToString('o')
        $python=Join-Path $projectRoot '.venv\Scripts\python.exe'
        $runtime=Join-Path $projectRoot 'tools\route_screen\tier1_campaign_runtime.py'
        $arguments=@('-B','-u',('"'+$runtime+'"'),'--run','--slice',"$Slice")
        if ($PreflightOnly) { $arguments+='--preflight-only'; Write-Host 'PREFLIGHT ONLY: long evidence check + 6 small provider checks; no episodes.' }
        else { Write-Host 'Full slice: checks first, then assignments in frozen order until the cap or a clear stop reason.' }
        Write-Host 'The first stage re-verifies retained evidence (can take 10-30 minutes with no percentage). Progress lines appear below.'
        $process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'RUNNER_ERROR.log')
        @{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');launch_started=$since;slice=$Slice;preflight_only=[bool]$PreflightOnly} |
            ConvertTo-Json | Set-Content -LiteralPath $processPath -Encoding UTF8
        Write-Host "Supervisor started, PID $($process.Id). Output: $out"
    }
} finally { $lock.Dispose() }
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_tier1_slice.ps1') -Slice $Slice -Since $since } else { Write-Host "Watch with: scripts\watch_tier1_slice.ps1 -Slice $Slice" }
