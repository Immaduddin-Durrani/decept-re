param([switch]$NoWatch)
$ErrorActionPreference='Stop'
$inputsRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$planPath=Join-Path $inputsRoot 'data\tier0-high-qualification\plans\super-same-binary-retry-v1\PLAN.json'
$metadata=Get-Content -LiteralPath $planPath -Raw | ConvertFrom-Json
$allowed=Join-Path $inputsRoot 'data\tier0-high-qualification\runs'
if ($metadata.inputs -ne $inputsRoot -or $metadata.version -ne 'high-reasoning-qualification-v1' -or @($metadata.cases).Count -ne 1 -or $metadata.replacement_amendment.version -ne 'super-same-binary-retry-v1') { throw 'Wrong predeclared replacement.' }
if ((Get-FileHash -LiteralPath (Join-Path $allowed 'ALLOWANCE.json') -Algorithm SHA256).Hash.ToLowerInvariant() -ne $metadata.continuation.allowance_sha256) { throw 'Allowance changed. Preserve evidence and review before any continuation.' }
if (@(Get-Process -Name qemu-system-x86_64 -ErrorAction SilentlyContinue).Count) { throw 'A guest is active; preserve it.' }
Write-Host 'One amended Super HIGH retry of original program high-clean-v1-001, seed 928511; exact binary reused. Original NA and twelve records retained.'
Write-Host '24 turns / 1800 seconds / 250000 tokens including unknown reserves / 8192 generation / 20480 context / 3 submissions. No automatic repeat.'
Write-Host "Original campaign: 28800 seconds, 1440 requests, 3000000 tokens. Prior charge including preparation reserve: $($metadata.continuation.charged_s) seconds. No reset."
Write-Host 'New workload envelope: at most 120 request attempts and 250000 tokens, within the remaining original campaign allowance.'
Write-Host 'Estimate: up to 30 minutes for the model episode, plus image preparation, VM startup and export (roughly 5-15 minutes extra).'
# Architecture 6.14 requires current hosted quota at the point of launch.
[long]$availableRequests=0
[long]$availableTokens=0
$requestAnswer=Read-Host 'How many provider requests are available now for this key? Enter a whole number'
$tokenAnswer=Read-Host 'How many provider tokens are available now for this key? Enter a whole number'
if (-not [long]::TryParse($requestAnswer,[ref]$availableRequests) -or $availableRequests -lt 120 -or -not [long]::TryParse($tokenAnswer,[ref]$availableTokens) -or $availableTokens -lt 250000) { throw 'Need current available quota of at least 120 requests and 250000 tokens; nothing launched or claimed.' }
$confirmation=Read-Host 'Authorize this ONE same-binary retry within the displayed remaining campaign budget? Type YES'
if ($confirmation -cne 'YES') { throw 'Not authorized; nothing launched or claimed.' }
if ((Get-FileHash -LiteralPath (Join-Path $allowed 'ALLOWANCE.json') -Algorithm SHA256).Hash.ToLowerInvariant() -ne $metadata.continuation.allowance_sha256) { throw 'Allowance changed while confirming quota; nothing launched.' }
$out=Join-Path $allowed ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
$authorization=Get-Content -LiteralPath (Join-Path $metadata.continuation.previous 'AUTHORIZATION.json') -Raw | ConvertFrom-Json
$authorization.plan_sha256=(Get-FileHash -LiteralPath $planPath -Algorithm SHA256).Hash.ToLowerInvariant()
$authorization | Add-Member -Force -NotePropertyName inherited_authorization -NotePropertyValue $true
$authorization | Add-Member -Force -NotePropertyName replacement_authorized -NotePropertyValue $true
$authorization | Add-Member -Force -NotePropertyName fresh_available_requests -NotePropertyValue $availableRequests
$authorization | Add-Member -Force -NotePropertyName fresh_available_tokens -NotePropertyValue $availableTokens
$authorization | Add-Member -Force -NotePropertyName quota_confirmed_at -NotePropertyValue ([datetime]::UtcNow.ToString('o'))
$authorization | Add-Member -Force -NotePropertyName continuation_basis -NotePropertyValue 'One explicitly authorized amended same-binary retry, fresh quota confirmed at launch; original cumulative caps and all previous charges retained.'
$authorization | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'AUTHORIZATION.json') -Encoding UTF8
$python=Join-Path $inputsRoot '.venv\Scripts\python.exe'
$runner=Join-Path $inputsRoot 'tools\route_screen\high_retry_resume.py'
$arguments=@('-B','-u',('"'+$runner+'"'),'--run','--inputs',('"'+$inputsRoot+'"'),'--plan',('"'+$planPath+'"'),'--output',('"'+$out+'"'))
$process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $inputsRoot -WindowStyle Hidden -PassThru `
 -RedirectStandardOutput (Join-Path $out 'CONSOLE.log') -RedirectStandardError (Join-Path $out 'SUPERVISOR_STDERR.log')
@{pid=$process.Id;start_time=$process.StartTime.ToUniversalTime().ToString('o');output=$out} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'PROCESS.json') -Encoding UTF8
Write-Host "Reviewed Super replacement started, PID $($process.Id). Output: $out"
Write-Host 'No compiler or model serving replay. One analysis/oracle pair; all model work sequential. Below 6 GiB warns; critical 256 MiB/5-second stop retained.'
Write-Host 'Original NA stays NA. A valid solve or failure counts in the declared screening set; another infrastructure error stops without another replacement.'
if (-not $NoWatch) { & (Join-Path $PSScriptRoot 'watch_high_qualification.ps1') -Output $out }
