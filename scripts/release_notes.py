"""Print what CHANGELOG.md says about the version in pyproject.toml, as the text of its release."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent.parent


def version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]


def notes() -> str:
    text = (ROOT / "CHANGELOG.md").read_text("utf-8")
    entry = re.search(rf"^## {re.escape(version())} [^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not entry:
        raise SystemExit(f"CHANGELOG.md has no entry for {version()}")
    return entry[1].strip()


if __name__ == "__main__":
    print(notes())
