param([ValidateRange(4,24)][double]$Hours=16,[switch]$ReviewedFullStateStop)
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$expected=('AUTHORIZE WORKER01 EQUALTAIL366 {0}H' -f $Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture))
Write-Host 'Adopted worker01 retained366IDs only. Saved state and budgets retained. Historical qualification waiver; no fresh qualification pass. Peer adoption not asserted.'
$typed=(Read-Host "Type $expected").Trim().ToUpperInvariant()
if($typed -cne $expected){throw 'Confirmation mismatch; nothing launched.'}
Push-Location $projectRoot
try {
 $taskArgs=@('-B','-u','.\scripts\run_worker01_equal_tail.py','--run','--hours',"$Hours",'--confirm',$expected)
 if($ReviewedFullStateStop){$taskArgs+='--reviewed-fullstate-stop'}
 & .\.venv\Scripts\python.exe @taskArgs
 if($LASTEXITCODE -ne 0){throw 'Window halted; preserve evidence and obtain reviewed recovery before reuse.'}
} finally {Pop-Location}
