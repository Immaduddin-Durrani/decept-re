# Pins the public Mistral Large 4 tokenizer (3 small files, about 28 MB, no model weights) so it can join the pilot roster. Run once.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { $python='python' }
& $python '-B' (Join-Path $projectRoot 'tools\route_screen\pin_candidate_tokenizer.py') '--repo' 'mistralai/Mistral-Large-4-1T-A52B' '--dir' 'Mistral-Large-4-1T-A52B'
