param([string]$Run)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot)
if(-not $Run){$Run=(Get-ChildItem -LiteralPath 'data/portable-windows/worker/runs' -Directory | Sort-Object Name -Descending | Select-Object -First 1).FullName}
$log=Join-Path $Run 'PROGRESS.jsonl'
Write-Host "Monitoring $Run | Ctrl+C stops only this monitor"
while(-not (Test-Path -LiteralPath $log)){Start-Sleep -Milliseconds 500}
Get-Content -LiteralPath $log -Tail 15 -Wait | ForEach-Object {
 try {$r=$_ | ConvertFrom-Json; if($r.event -ne 'HEARTBEAT'){ $detail=@(); foreach($k in @('episode','outcome','steps','reason')){if($null -ne $r.$k){$detail+=("{0}={1}" -f $k,$r.$k)}}; '{0,7:N0}s | {1} | {2}' -f $r.elapsed_s,$r.event,($detail -join ' ') }} catch {}
}
