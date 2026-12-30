"""Tie each result to the code that it was measured with.

A result file keeps a fingerprint of everything in this repository that can change the result. The tests
compare it with the code, so that nobody can change how answers are found and keep the old numbers.

Not part of the fingerprint: new versions of the Python packages, and what setup downloads apart from the
language model and llama.cpp, which is the search model and the public judgments.
"""

import ast
import hashlib
from pathlib import Path

from k_ethical import install

ROOT = Path(__file__).parent.parent
SCRIPTS = {
    "answers": "evaluate.py",
    "citations": "evaluate_citations.py",
    "draft": "evaluate_draft.py",
    "unseen": "evaluate_unseen.py",
}


def files(kind: str) -> list[Path]:
    """The script, our own modules that it uses directly or through others, and the invented firm."""
    # Of the setup only the versions of the AI count, see below. The rest of it cannot change an answer.
    left_out = {ROOT / "src" / "k_ethical" / "install.py", ROOT / "scripts" / "measured.py"}
    found, waiting = set(), [ROOT / "scripts" / SCRIPTS[kind]]
    while waiting:
        file = waiting.pop()
        if file not in found | left_out:
            found.add(file)
            waiting += _imported(file)
    if kind == "answers":
        firm = (ROOT / "sample" / "firm").rglob("*")
        # Not .DS_Store, and not the lock file of a document that is open in Word.
        found |= {file for file in firm if file.is_file() and not file.name.startswith((".", "~$"))}
    return sorted(found, key=_name)


def fingerprint(kind: str) -> str:
    total = hashlib.sha256()
    if kind in ("answers", "unseen"):
        total.update(f"{install.LANGUAGE_MODEL.sha256} {install.LLAMA_WINDOWS.sha256}".encode())
    for file in files(kind):
        content = file.read_bytes()
        if file.suffix in (".py", ".txt"):  # Git may change the line endings of these
            content = content.replace(b"\r\n", b"\n")
        total.update(f"\n{_name(file)} {hashlib.sha256(content).hexdigest()}".encode())
    return total.hexdigest()[:16]


def _name(file: Path) -> str:
    return file.relative_to(ROOT).as_posix()


def _imported(file: Path) -> list[Path]:
    names = set()
    for node in ast.walk(ast.parse(file.read_text("utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names |= {node.module} | {f"{node.module}.{alias.name}" for alias in node.names}
    places = [
        folder / (name.replace(".", "/") + ".py")
        for name in names
        for folder in (ROOT / "scripts", ROOT / "src")
    ]
    return [place for place in places if place.exists()]
