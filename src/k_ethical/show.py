"""Print passages and findings in a terminal."""

import re
import shutil
import textwrap
import unicodedata
from collections.abc import Callable, Sequence

from k_ethical.citations import Finding

Write = Callable[[str], None]

# Characters that reverse the direction of text, so that it reads differently from what it is.
_DIRECTION = frozenset("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


def plain(text: str) -> str:
    """One line without hidden codes. A file could use them to change what the terminal shows."""
    text = re.sub(r"\s+", " ", text)
    return "".join(
        c for c in text if c not in _DIRECTION and unicodedata.category(c) != "Cc"
    ).strip()


def block(text: str, indent: str = "    ") -> str:
    """Text from a file, wrapped to the width of the window. Its line breaks are kept."""
    width = max(40, min(100, shutil.get_terminal_size().columns - 1))
    lines = [plain(line) for line in text.splitlines()]
    return "\n".join(
        textwrap.fill(line, width, initial_indent=indent, subsequent_indent=indent)
        for line in lines
        if line
    )


def findings(found: Sequence[Finding], write: Write) -> None:
    for finding in found:
        write(f"\n[{finding.result}] {plain(finding.cited)}")
        lines = [("Quote", finding.quote), ("Case", finding.case), ("Place", finding.place)]
        lines += [("Text", finding.source_text), *(("Note", note) for note in finding.notes)]
        for label, value in lines:
            if value:
                write(f"  {label + ':':<7}{plain(value)}")
    write(f"\n{len(found)} citations and quotes looked at. Anything not listed was not checked.")
