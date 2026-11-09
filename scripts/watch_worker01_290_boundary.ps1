param([Parameter(Mandatory=$true)][string]$RunDirectory)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$homePath=Join-Path $projectRoot 'data\tier1-campaign\emh30x1-v1'
$runPath=(Resolve-Path -LiteralPath $RunDirectory).ProviderPath
$runsPath=[IO.Path]::GetFullPath((Join-Path $homePath 'runs'))
if([IO.Directory]::GetParent($runPath).FullName -ne $runsPath){throw 'Select one original-PC run folder.'}
$assignment=Get-Content -Raw -LiteralPath (Join-Path $projectRoot 'portable\tier1_windows\allocations\team-50-15-35-v1\worker-01.json') | ConvertFrom-Json
if($assignment.assignment_sha256 -ne 'e668893adb68033ae308c4db6872158cff5b9bc6005393540b968962c1762157'){throw 'Assignment changed; review boundary policy.'}
Write-Host 'User-run graceful boundary watcher. No solver is killed. At 289 completed, request stop before the next dispatch; actual safe count can differ and must be retained.'
while($true){
 if(Test-Path -LiteralPath (Join-Path $runPath 'SUMMARY.json')){
  Write-Host 'Window ended; inspect SUMMARY.json and cleanup before another window.'
  break
 }
 try {$ledger=Get-Content -Raw -LiteralPath (Join-Path $homePath 'CAMPAIGN_LEDGER.json') | ConvertFrom-Json} catch {Start-Sleep -Seconds 2;continue}
 if($ledger.assignment_sha256 -ne $assignment.assignment_sha256){throw 'Ledger binding changed; no stop marker written.'}
 $done=@($assignment.owned_episode_ids | Where-Object { $ledger.cells.$_.status -eq 'completed' }).Count
 Write-Host ('Completed {0}/290' -f $done)
 if($done -ge 289){
  $stopPath=Join-Path $homePath 'ASSIGNED_STOP_REQUESTED'
  if(-not(Test-Path -LiteralPath $stopPath)){[IO.File]::WriteAllText($stopPath,'User-authorized graceful stop near 290; finish current episode and retain actual totals.')}
  Write-Host 'Graceful stop requested. Keep the runner open until its final summary and cleanup. A later bounded window may be needed if it stops at 289.'
  break
 }
 Start-Sleep -Seconds 2
}
