"""Run with the project .venv Python; no credential or path logic here."""
from src.decept_re.kaggle.launcher import main

if __name__ == "__main__":
    raise SystemExit(main())
