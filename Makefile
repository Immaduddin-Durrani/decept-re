# Override PYTHON if your project interpreter has another location.
ifeq ($(OS),Windows_NT)
PYTHON ?= .venv/Scripts/python.exe
else
PYTHON ?= .venv/bin/python
endif

.PHONY: setup test lint smoke smoke-walking check
setup:
	$(PYTHON) -m pip install -r requirements-dev.txt
	$(PYTHON) -m pip install --no-build-isolation --no-deps -e .
test:
	$(PYTHON) -m pytest -q
lint:
	$(PYTHON) -m ruff check src tests kaggle_project.py
smoke:
	$(PYTHON) -m decept_re.foundation
check: lint test smoke
smoke-walking:
	$(PYTHON) -m decept_re.orchestration.walking
