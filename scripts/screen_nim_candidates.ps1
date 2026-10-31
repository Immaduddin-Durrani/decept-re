param([switch]$Roster,[int]$Probes=3,[string]$Models,[switch]$ListOnly,[switch]$DryRun,[switch]$AllMatches,[string]$Variant='default')
# Light responsiveness/format screen for candidate NIM models (deepseek-v4.1-flash, minimax-m3.1, mistral-large-4, gemma-4-31b, gpt-oss-20b, muse-glimmer, laguna-xs-2.1).
# Sends a few streaming agent-shaped requests per model, no VM and no episode. -Roster adds your current three models
# for a same-hour comparison. -ListOnly resolves the exact catalogue ids (one GET /models). -DryRun sends nothing.
# Default: 7 candidates x 2 prompt shapes x 3 probes = 42 requests (about 10-70 min; a model that fails 3 times in a row is skipped).
# Results: data\pilot-harder\model-screen\<timestamp>\ (PROBES.jsonl, SUMMARY.json, SUMMARY.txt). Ctrl+C is safe.
$ErrorActionPreference='Stop'
$projectRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$python=Join-Path $projectRoot '.venv\Scripts\python.exe'
$arguments=@('-B','-u',(Join-Path $projectRoot 'tools\route_screen\nim_candidate_screen.py'),'--probes',"$Probes")
if ($Roster) { $arguments+='--roster' }
if ($Models) { $arguments+=@('--models',$Models) }
if ($ListOnly) { $arguments+='--list-only' }
if ($DryRun) { $arguments+='--dry-run' }
if ($AllMatches) { $arguments+='--all-matches' }
if ($Variant -ne 'default') { $arguments+=@('--variant',$Variant) }
& $python @arguments
if ($LASTEXITCODE -ne 0) { throw 'Screen did not finish; see the message above.' }
