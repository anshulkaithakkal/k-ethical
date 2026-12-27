"""Where the app keeps its data. Everything lives in one folder on this machine."""

import os
from pathlib import Path

# Read by libraries at import time, so this module is imported before them.
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("DO_NOT_TRACK", "1")

EMBED_MODEL = "BAAI/bge-small-en-v1.5"


def home() -> Path:
    """The data folder: $K_ETHICAL_HOME, or .k-ethical in the user's home folder."""
    folder = Path(os.environ.get("K_ETHICAL_HOME") or Path.home() / ".k-ethical").expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        folder.chmod(0o700)
    return folder


def firm_db() -> Path:
    return home() / "firm.db"


def cases_db() -> Path:
    return home() / "cases.db"


def models_dir() -> Path:
    folder = home() / "models"
    folder.mkdir(exist_ok=True)
    return folder
