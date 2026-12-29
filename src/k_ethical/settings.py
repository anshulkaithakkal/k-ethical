"""Where the app keeps its data. Everything lives in one folder on this machine."""

import os
from pathlib import Path

# Read by libraries at import time, so this module is imported before them.
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("DO_NOT_TRACK", "1")
os.environ.setdefault("HF_HUB_VERBOSITY", "error")
# ONNX Runtime runs the search model, and reports its use to Microsoft unless this is set. It is always
# set here, because nothing may leave the office, whatever another package or this computer prefers.
# The Windows version ignores it, so search.py also switches the reports off itself.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
GET_IT = "Start k-ethical again and say yes to the download."  # when a model or the data is missing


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


def sample() -> Path | None:
    """The invented firm that comes with the Windows download, for trying the app out."""
    folder = Path(os.environ.get("K_ETHICAL_SAMPLE") or "nowhere")
    return folder if folder.is_dir() else None


def models_dir() -> Path:
    folder = home() / "models"
    folder.mkdir(exist_ok=True)
    return folder
