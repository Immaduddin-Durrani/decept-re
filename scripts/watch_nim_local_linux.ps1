param([switch]$FullContext, [switch]$VerboseTrace,
      [string]$Output = 'data/nim-local-linux/budget-v1')
$projectRoot = Split-Path -Parent $PSScriptRoot
$arguments = @('-u', 'scripts/view_nim_local_linux.py')
$arguments += @('--output', $Output)
if ($VerboseTrace) { $arguments += '--verbose' }
if ($FullContext) { $arguments += '--full-context' }
Push-Location -LiteralPath $projectRoot
try { & (Join-Path $projectRoot '.venv/Scripts/python.exe') @arguments }
finally { Pop-Location }
