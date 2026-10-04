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

Use Python 3.11 and a project-local virtual environment. From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

`requirements.txt` pins shared runtime packages and their transitive dependencies.
`.venv` and `.env` are ignored by Git. Use the environment's Python explicitly;
activation is optional. Copy `.env.example` to `.env` if needed and fill in your project account's
`KAGGLE_USERNAME` and `KAGGLE_API_TOKEN`. The launcher verifies token identity
before running a command and isolates all credential fallbacks:

```powershell
.\.venv\Scripts\python.exe kaggle_project.py --verify-account
.\.venv\Scripts\python.exe kaggle_project.py -- --version
.\.venv\Scripts\python.exe kaggle_project.py -- kernels list -m
```

Only read-only commands are enabled. Upload/run/auth/config commands are blocked
until the architecture's quota-aware launch protocol is implemented. Ordinary
`kaggle` commands outside this launcher keep their existing account configuration.
Use the launcher for this project; a `.env` file alone does not switch accounts.
The bootstrap stays thin; implementation lives in `src/decept_re/`.

Run offline credential-isolation checks with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

GPU-serving packages and Linux binary-analysis/sandbox tools require separate
Kaggle profiles and smoke tests. No GPU session was launched.

See [dependency setup notes](docs/dependency_setup.md) for the proposal comparison
and remaining setup.
