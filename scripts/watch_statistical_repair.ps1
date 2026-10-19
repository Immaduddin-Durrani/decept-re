param([Parameter(Mandatory=$true)][string]$Output)
$ErrorActionPreference='Stop'
$out=[IO.Path]::GetFullPath($Output)
Write-Host "Statistical repair: three independent CPU input grids, shared memory cap. Output: $out"
Write-Host 'Ctrl+C stops this viewer only; the supervised workload continues.'
$seen=0
while ($true) {
 $progress=Join-Path $out 'PROGRESS.jsonl'
 if (Test-Path -LiteralPath $progress) {
  $lines=@(Get-Content -LiteralPath $progress)
  while ($seen -lt $lines.Count) {
   try {
    $row=$lines[$seen] | ConvertFrom-Json
    Write-Host ('{0,8:N1}s | {1} | {2}' -f $row.elapsed_s,$row.stage,$row.event)
    if ($null -ne $row.completed) { Write-Host ("Progress: {0}/{1} {2}" -f $row.completed,$row.total,$row.scenario) }
    if ($row.reason) { Write-Host $row.reason }
    $seen++
   } catch { break }
  }
 }
 $summary=Join-Path $out 'SUMMARY.json'
 if (Test-Path -LiteralPath $summary) {
  $value=Get-Content -LiteralPath $summary -Raw | ConvertFrom-Json
  Write-Host "STATUS: $($value.status)"
  if ($value.error) { Write-Host "Reason: $($value.error)" }
  Write-Host "Summary: $summary"
  foreach ($name in @('previous_low/RESULT.json','current_high/RESULT.json','planned_roster_sensitivity/RESULT.json','previous_low/PARTIAL.json','current_high/PARTIAL.json','planned_roster_sensitivity/PARTIAL.json','INTAKE.json')) {
   $report=Join-Path $out $name
   if (Test-Path -LiteralPath $report) { Write-Host "Report: $report" }
  }
  Write-Host 'Review report conclusions: completion does not mean all models eligible, statistics adequate, settings frozen or Tier 1 authorized.'
  break
 }
 $processPath=Join-Path $out 'PROCESS.json'
 if (Test-Path -LiteralPath $processPath) {
  $metadata=Get-Content -LiteralPath $processPath -Raw | ConvertFrom-Json
  $process=Get-Process -Id $metadata.pid -ErrorAction SilentlyContinue
  $matches=$false
  if ($process) { $matches=$process.StartTime.ToUniversalTime().Ticks -eq ([datetime]$metadata.start_time).ToUniversalTime().Ticks }
  if (-not $matches) {
   Start-Sleep -Seconds 2
   if (Test-Path -LiteralPath $summary) { continue }
   Write-Host 'Supervisor exited without summary. Preserve logs and allowance; inspect RUNNER_ERROR.log and ERROR.log.'
   break
  }
 }
 Start-Sleep -Seconds 2
}
