param([int]$AssetDownloadPid = 0, [string]$Config = 'configs/nim_local_linux.json', [switch]$AcceptSourceFix)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$configPath = [IO.Path]::GetFullPath((Join-Path $projectRoot $Config))
if (-not $configPath.StartsWith($projectRoot + [IO.Path]::DirectorySeparatorChar)) { throw 'Config must be inside the project.' }
$settings = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
if ($settings.custom_runtime -eq 'scripts/nim_candidate_runtime.py' -or $settings.runner -in @('decept_re.kaggle.scaffold_comparison','decept_re.kaggle.scaffold_repeat','decept_re.kaggle.control_exposure','decept_re.kaggle.retirement_recovery','decept_re.kaggle.cue_materials')) {
    $candidateProcesses = @(Get-CimInstance Win32_Process | Where-Object {
        $_.Name -match '^python(w)?\.exe$' -and ($_.CommandLine -like '*nim_candidate_runtime.py*' -or $_.CommandLine -like '*decept_re.kaggle.scaffold_comparison*' -or $_.CommandLine -like '*decept_re.kaggle.scaffold_repeat*' -or ($_.CommandLine -like '*decept_re.kaggle.control_exposure*' -or ($_.CommandLine -like '*decept_re.kaggle.retirement_recovery*' -or $_.CommandLine -like '*decept_re.kaggle.cue_materials*'))) -and
        ($_.CommandLine.Contains($configPath) -or ($settings.runner -in @('decept_re.kaggle.scaffold_repeat','decept_re.kaggle.control_exposure','decept_re.kaggle.retirement_recovery','decept_re.kaggle.cue_materials') -and $_.CommandLine.Contains($projectRoot) -and ($_.CommandLine -like '*decept_re.kaggle.scaffold_repeat*' -or ($_.CommandLine -like '*decept_re.kaggle.control_exposure*' -or ($_.CommandLine -like '*decept_re.kaggle.retirement_recovery*' -or $_.CommandLine -like '*decept_re.kaggle.cue_materials*')))))
    })
    if ($candidateProcesses.Count -gt 0) { throw 'A candidate batch child is still running. Use the viewer.' }
}
$reportRoot = [IO.Path]::GetFullPath((Join-Path $projectRoot $settings.output))
$dataRoot = [IO.Path]::GetFullPath((Join-Path $projectRoot 'data')) + [IO.Path]::DirectorySeparatorChar
if (-not $reportRoot.StartsWith($dataRoot)) { throw 'Reports must stay inside project data.' }
New-Item -ItemType Directory -Path $reportRoot -Force | Out-Null
$pidPath = Join-Path $reportRoot 'PROCESS.json'
if (Test-Path -LiteralPath $pidPath) {
    $previous = Get-Content -LiteralPath $pidPath -Raw | ConvertFrom-Json
    $existing = Get-Process -Id $previous.pid -ErrorAction SilentlyContinue
    if ($existing -and $existing.StartTime.ToUniversalTime().ToString('o') -eq $previous.start_time) {
        throw 'A local Linux batch is already running. Use the viewer.'
    }
}
$launchArgs = @('-NoProfile','-ExecutionPolicy','Bypass','-File',
    ('"' + (Join-Path $PSScriptRoot 'run_nim_local_linux.ps1') + '"'),
    '-AssetDownloadPid', $AssetDownloadPid, '-Config', ('"' + $configPath + '"'))
if ($AcceptSourceFix) { $launchArgs += '-AcceptSourceFix' }
$process = Start-Process -FilePath 'powershell.exe' -ArgumentList $launchArgs `
    -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $reportRoot 'CONSOLE.log') `
    -RedirectStandardError (Join-Path $reportRoot 'ERROR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o')} |
    ConvertTo-Json | Set-Content -LiteralPath $pidPath
Write-Host "Started local Linux batch, PID $($process.Id). Request cap: $($settings.max_requests)."
Write-Host "Batch hard limit: $($settings.batch_seconds) seconds; estimates are documented in the comparison plan."
Write-Host "Monitor: & '$PSScriptRoot/watch_nim_local_linux.ps1' -Output '$($settings.output)'"
Write-Host "Outputs: $reportRoot"
