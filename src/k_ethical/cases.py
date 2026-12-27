"""The public Supreme Court data: which cases exist, and the text of recent judgments.

Source: https://registry.opendata.aws/indian-supreme-court-judgments/ (CC-BY-4.0).
Nothing here uses the network. `install.py` downloads the files that `add_*` reads.
"""

import io
import json
import re
import zlib
from bisect import bisect_right
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import pypdf

from k_ethical.extract import Extraction, Section, _clean
from k_ethical.names import name_words
from k_ethical.store import Store

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL UNIQUE,
    petitioner TEXT NOT NULL,
    respondent TEXT NOT NULL,
    neutral TEXT NOT NULL,
    scr TEXT NOT NULL,
    decided TEXT NOT NULL,
    pages BLOB,
    judgment_start INTEGER
);
CREATE INDEX IF NOT EXISTS cases_neutral ON cases(neutral);
CREATE INDEX IF NOT EXISTS cases_scr ON cases(scr);
CREATE VIRTUAL TABLE IF NOT EXISTS case_names USING fts5(names);
"""
_COLUMNS = "id, path, petitioner, respondent, neutral, scr, decided"
_JUDGMENT = re.compile(r"(?m)^\s*Judgment\s*/\s*Order of the Supreme Court\s*$")
_AFTER_JUDGMENT = re.compile(
    r"^\s*(?:Result of the Case\s*:|\W?\s*Headnotes prepared by\s*:)", re.I | re.M
)
_PAGE_HEADER = re.compile(
    r"^\s*(\d+\s+)?\[\d{4}\]\s*(Supp\.?\s*)?\d*\s*S\.?C\.?R\.?\s*\d*\s*$", re.I
)


@dataclass(frozen=True)
class Case:
    id: int
    path: str
    petitioner: str
    respondent: str
    neutral: str  # "2024 INSC 735", or "" when the source gives none
    scr: str  # "[2024] 10 S.C.R. 108"
    decided: str  # "2024-09-25"

    @property
    def title(self) -> str:
        return f"{self.petitioner} v. {self.respondent}" if self.respondent else self.petitioner

    @property
    def citation(self) -> str:
        return " : ".join(c for c in (self.neutral, self.scr) if c)


@dataclass
class Judgment:
    """The text of one judgment. Before `start` is the editors' headnote, not the court's words."""

    pages: list[str]
    first_page: int
    start: int | None

    @cached_property
    def text(self) -> str:
        return "\n".join(self.pages)

    @cached_property
    def end(self) -> int:
        """Where the court's words end. The editors add the result and their names below them."""
        match = _AFTER_JUDGMENT.search(self.text, self.start or 0)
        return match.start() if match else len(self.text)

    def page_at(self, position: int) -> int:
        """The S.C.R. page number at a position in `text`."""
        starts, total = [], 0
        for page in self.pages:
            starts.append(total)
            total += len(page) + 1
        return self.first_page + bisect_right(starts, position) - 1


def neutral(year: str | int, number: str | int) -> str:
    return f"{int(year)} INSC {int(number)}"


def scr(year: str | int, supplement: bool, volume: str | int | None, page: str | int) -> str:
    return f"[{int(year)}] {'Supp. ' if supplement else ''}{int(volume or 1)} S.C.R. {int(page)}"


class Cases:
    def __init__(self, store: Store) -> None:
        self.store = store
        self.db = store.db
        self.db.executescript(_SCHEMA)

    # --- lookup ---

    def by_neutral(self, citation: str) -> list[Case]:
        return self._find("neutral = ?", citation)

    def by_scr(self, citation: str) -> list[Case]:
        return self._find("scr = ?", citation)

    def by_path(self, path: str) -> Case | None:
        return next(iter(self._find("path = ?", path)), None)

    def by_words(self, words: Iterable[str], years: tuple[int, int] | None = None) -> list[Case]:
        """Cases whose party names contain all these `name_words`, decided in these years."""
        match = " AND ".join(f'"{w}"' for w in words)
        if not match:
            return []
        first, last = years or (0, 9999)
        rows = self.db.execute(
            f"SELECT {_COLUMNS} FROM cases WHERE id IN"
            " (SELECT rowid FROM case_names WHERE case_names MATCH ?)"
            " AND substr(decided, 1, 4) BETWEEN ? AND ? ORDER BY id",
            (match, f"{first:04}", f"{last:04}"),
        )
        return [Case(*row) for row in rows]

    def judgment(self, case: Case) -> Judgment | None:
        pages, start = self.db.execute(
            "SELECT pages, judgment_start FROM cases WHERE id = ?", (case.id,)
        ).fetchone()
        if pages is None:
            return None
        return Judgment(json.loads(zlib.decompress(pages)), int(case.scr.split()[-1]), start)

    def coverage(self) -> dict[str, int]:
        cases, texts = self.db.execute("SELECT COUNT(*), COUNT(pages) FROM cases").fetchone()
        return {"cases": cases, "texts": texts}

    def _find(self, condition: str, value: str) -> list[Case]:
        rows = self.db.execute(
            f"SELECT {_COLUMNS} FROM cases WHERE {condition} ORDER BY id", (value,)
        )
        return [Case(*row) for row in rows]

    # --- building ---

    def add_metadata(self, rows: Iterable[Mapping[str, str | None]]) -> int:
        """Add cases from the data set's metadata. Repeated rows count once."""
        added = 0
        with self.db:
            for row in rows:
                match = re.fullmatch(
                    r"\[(\d{4})\] (SUPP\. )?(\d+) S\.C\.R\. (\d+)", (row["citation"] or "").strip()
                )
                if not match or not row["path"]:
                    continue
                year, supplement, volume, page = match.groups()
                number = re.fullmatch(r"(\d{4})INSC(\d+)", row["nc_display"] or "")
                petitioner, respondent = _parties(row)
                day, month, decided_year = (row["decision_date"] or "--").split("-")
                cursor = self.db.execute(
                    "INSERT OR IGNORE INTO cases(path, petitioner, respondent, neutral, scr, decided)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        row["path"],
                        petitioner,
                        respondent,
                        neutral(*number.groups()) if number else "",
                        scr(year, bool(supplement), volume, page),
                        f"{decided_year}-{month}-{day}",
                    ),
                )
                if cursor.rowcount:
                    added += 1
                    self.db.execute(
                        "INSERT INTO case_names(rowid, names) VALUES (?, ?)",
                        (
                            cursor.lastrowid,
                            " ".join(name_words(petitioner) + name_words(respondent)),
                        ),
                    )
        return added

    def add_judgment(self, path: str, pages: list[str], start: int | None) -> bool:
        """Add the text of a judgment, for quote checks and for search."""
        case = self.by_path(path)
        if case is None:
            return False
        judgment = Judgment(pages, int(case.scr.split()[-1]), start)
        self.db.execute(
            "UPDATE cases SET pages = ?, judgment_start = ? WHERE id = ?",
            (zlib.compress(json.dumps(pages).encode()), start, case.id),
        )
        self.store.add_document(
            f"Supreme Court {case.decided[:4]}", path, "", Extraction(_sections(judgment))
        )
        return True


def _parties(row: Mapping[str, str | None]) -> tuple[str, str]:
    left, _, right = " ".join((row["title"] or "").split()).partition(" versus")
    return left.strip(), right.strip()


def _sections(judgment: Judgment) -> list[Section]:
    """One section for each page, with the headnote marked as such."""
    sections, position = [], 0
    for number, page in enumerate(judgment.pages, start=judgment.first_page):
        cut = max(0, min(len(page), (judgment.start or 0) - position))
        for label, text in (("headnote, ", page[:cut]), ("", page[cut:])):
            if text.strip():
                sections.append(Section(f"{label}S.C.R. page {number}", text))
        position += len(page) + 1
    return sections


def read_judgment(source: bytes | Path) -> tuple[list[str], int | None]:
    """The pages of a judgment PDF without running headers, and where the judgment itself starts."""
    reader = pypdf.PdfReader(io.BytesIO(source) if isinstance(source, bytes) else source)
    pages = [_clean(_without_header(page.extract_text() or "")) for page in reader.pages]
    match = _JUDGMENT.search("\n".join(pages))
    return pages, match.end() if match else None


def _without_header(page: str) -> str:
    """Drop the page number and running title, which would cut a sentence in two."""
    lines = page.split("\n")
    if lines and _PAGE_HEADER.match(lines[0]):
        lines = lines[1:]
        if lines and ("Supreme Court Reports" in lines[0] or re.search(r"\sv\.?\s", lines[0])):
            lines = lines[1:]
    return "\n".join(lines)
