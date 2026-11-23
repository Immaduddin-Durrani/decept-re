param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('worker-01','worker-02','worker-03')][string]$Worker,
    [ValidateRange(4,24)][double]$Hours=24,
    [ValidateSet('auto','portable','original')][string]$Mode='auto',
    [switch]$Run,
    [switch]$PrimaryOnly
)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot)
$portablePython=Join-Path (Get-Location) 'data/portable-windows/venv/Scripts/python.exe'
$originalPython=Join-Path (Get-Location) '.venv/Scripts/python.exe'
$portableInstall=Test-Path -LiteralPath 'data/portable-windows/INSTALL.json'
$usePortable=($Mode -eq 'portable') -or (($Mode -eq 'auto') -and $portableInstall)
$python=if($usePortable){$portablePython}else{$originalPython}
if(!(Test-Path -LiteralPath $python)){throw "Study Python environment unavailable: $python"}
$options=@('-B','-u','-m','portable.tier1_windows.guidance80','--worker',$Worker,'--mode',$Mode)
if($PrimaryOnly){$options+='--primary-only'}
& $python @options
if($LASTEXITCODE -ne 0){throw 'Offline study identity checks failed.'}
if(!$Run){return}
$expected='AUTHORIZE NEMOTRON80 {0} {1}H' -f $Worker,$Hours.ToString('F2',[Globalization.CultureInfo]::InvariantCulture)
if((Read-Host "Type $expected") -cne $expected){throw 'Launch confirmation mismatch.'}
$options+=@('--run','--hours',$Hours.ToString([Globalization.CultureInfo]::InvariantCulture),'--confirm',$expected)
& $python @options
if($LASTEXITCODE -ne 0){throw 'Study halted. Preserve its ledger and original evidence for review.'}
