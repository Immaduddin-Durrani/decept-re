# decept-re

**Do False Clues Fool AI Reverse-Engineering Agents?**
CSE 455 (Computer Security) project.

We measure how much deliberately misleading non-code cues (symbol names, embedded strings, cipher-constant bait, runtime output) reduce a tool-using LLM agent's ability to recover a hidden secret from a self-built binary, with the validation logic held fixed. The central metric is the **deception penalty**: DP(m, c) = p(m, B0) - p(m, c, Misleading).

Scope: open-weight agents only. All binaries are authored by the team; no real software is analyzed.

## Status

Planning and scaffolding. The repo layout described in the architecture document is the target structure, not yet fully built.

## Read this first

**`PROMPTS (DON'T DELETE)/architecture.txt`** is the single source of truth for architecture, scope, method, workflow and constraints. Every person and every AI assistant must read it fully before touching code, notebooks, configs or data. It is a living document: update it in the same commit as any change that makes it stale.

## Workflow (summary)

- The repo is the source of truth. Kaggle is only a disposable GPU runtime.
- Edit and test locally (mock LLM, no GPU), commit, then push code and notebooks to Kaggle and pull results back.
- Work is split into independent, deterministic episodes that can be sharded across people and machines.
- Secrets never enter the repo: use `.env` locally and Kaggle Secrets on Kaggle.

## Team

Hamza (RTX 3090 + Kaggle), Immad (Kaggle), Rameez/Tabba (Kaggle).

## Setup

To be filled in once the skeleton lands (`make setup`, `.env.example`, Kaggle credentials).
