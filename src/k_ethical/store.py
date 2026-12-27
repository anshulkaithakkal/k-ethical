"""The index: one SQLite file with matters, documents, passages and their embeddings.

It only holds copies. Deleting the file loses nothing, because the firm's own files are never changed.
"""

import hashlib
import json
import os
import sqlite3
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from k_ethical.extract import Extraction, extract, split

UNFILED = "Unfiled"
Embedder = Callable[[Sequence[str]], np.ndarray]

# AUTOINCREMENT matters: without it, the id of a removed matter is given to the next new one, and a
# browser tab that is still open would show the wrong client's files.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS matters (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    matter_id INTEGER NOT NULL REFERENCES matters(id) ON DELETE CASCADE,
    path TEXT NOT NULL UNIQUE,
    digest TEXT NOT NULL,
    problems TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS passages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    matter_id INTEGER NOT NULL,
    locator TEXT NOT NULL,
    text TEXT NOT NULL,
    embedding BLOB
);
CREATE INDEX IF NOT EXISTS passages_document ON passages(document_id);
CREATE INDEX IF NOT EXISTS passages_matter ON passages(matter_id);
CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(
    text, content='passages', content_rowid='id', tokenize='porter unicode61'
);
CREATE TRIGGER IF NOT EXISTS passages_added AFTER INSERT ON passages BEGIN
    INSERT INTO passages_fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS passages_removed AFTER DELETE ON passages BEGIN
    INSERT INTO passages_fts(passages_fts, rowid, text) VALUES ('delete', old.id, old.text);
END;
"""


@dataclass(frozen=True)
class Passage:
    id: int
    matter: str
    document: str  # path inside the firm's folder
    locator: str
    text: str


@dataclass
class IndexReport:
    added: int = 0
    unchanged: int = 0
    removed: int = 0
    problems: list[tuple[str, str]] = field(default_factory=list)


class Store:
    def __init__(self, path: Path | str) -> None:
        # The web app answers requests on several threads; it takes a new Store for each one.
        self.db = sqlite3.connect(path, timeout=30)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.executescript(_SCHEMA)

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    # --- reading ---

    def matters(self) -> list[tuple[int, str, int]]:
        """(id, name, number of documents) for each matter, by name."""
        return self.db.execute(
            "SELECT m.id, m.name, COUNT(d.id) FROM matters m LEFT JOIN documents d"
            " ON d.matter_id = m.id GROUP BY m.id ORDER BY m.name"
        ).fetchall()

    def problems(self) -> list[tuple[str, str]]:
        """(document, what could not be read) for every gap in the index."""
        rows = self.db.execute("SELECT path, problems FROM documents ORDER BY path")
        return [(path, problem) for path, text in rows for problem in json.loads(text)]

    def root(self) -> Path | None:
        row = self.db.execute("SELECT value FROM meta WHERE key = 'root'").fetchone()
        return Path(row[0]) if row else None

    @contextmanager
    def one_moment(self) -> Iterator[None]:
        """Let several reads see the same state, even if the folder is being indexed meanwhile."""
        if self.db.in_transaction:
            yield
            return
        self.db.execute("BEGIN")
        try:
            yield
        finally:
            self.db.rollback()  # nothing was written

    def passages(self, ids: Sequence[int], matters: Sequence[int] | None = None) -> list[Passage]:
        """The passages with these ids, in the order given. `matters` is checked again here."""
        marks = ",".join("?" * len(ids))
        condition, values = "", list(ids)
        if matters is not None:
            condition = f" AND p.matter_id IN ({','.join('?' * len(matters))})"
            values += matters
        rows = self.db.execute(
            "SELECT p.id, m.name, d.path, p.locator, p.text FROM passages p"
            " JOIN documents d ON d.id = p.document_id JOIN matters m ON m.id = p.matter_id"
            f" WHERE p.id IN ({marks}){condition}",
            values,
        )
        found = {row[0]: Passage(*row) for row in rows}
        return [found[i] for i in ids if i in found]

    # --- writing ---

    def add_document(self, matter: str, path: str, digest: str, content: Extraction) -> None:
        """Add a document, replacing any earlier version of it."""
        self.db.execute("DELETE FROM documents WHERE path = ?", (path,))
        self.db.execute("INSERT OR IGNORE INTO matters(name) VALUES (?)", (matter,))
        (matter_id,) = self.db.execute(
            "SELECT id FROM matters WHERE name = ?", (matter,)
        ).fetchone()
        document_id = self.db.execute(
            "INSERT INTO documents(matter_id, path, digest, problems) VALUES (?, ?, ?, ?)",
            (matter_id, path, digest, json.dumps(content.problems)),
        ).lastrowid
        self.db.executemany(
            "INSERT INTO passages(document_id, matter_id, locator, text) VALUES (?, ?, ?, ?)",
            [
                (document_id, matter_id, passage.locator, passage.text)
                for section in content.sections
                for passage in split(section)
            ],
        )

    def index_folder(self, root: Path, embed: Embedder | None = None) -> IndexReport:
        """Bring the index in line with a folder in which each subfolder is a matter.

        The index follows one folder. Pointing it at another one replaces what it held.
        """
        root = root.expanduser().resolve()
        if not root.is_dir():
            raise NotADirectoryError(f"{root} is not a folder")
        report = IndexReport()
        with self.db:
            if self.root() != root:
                self.db.execute("DELETE FROM documents")
            self.db.execute("INSERT OR REPLACE INTO meta VALUES ('root', ?)", (str(root),))
            known = dict(self.db.execute("SELECT path, digest FROM documents"))
            for file, problem in _files(root):
                path = file.relative_to(root)
                name = path.as_posix()
                if problem is None:
                    try:
                        digest = hashlib.sha256(file.read_bytes()).hexdigest()
                    except OSError as error:
                        problem = f"could not be opened ({error.strerror})"
                if problem is not None:
                    # Any old copy leaves the index, and the gap is listed instead.
                    digest = f"problem: {problem}"
                if known.pop(name, None) == digest:
                    report.unchanged += 1
                    continue
                content = Extraction(problems=[problem]) if problem else extract(file)
                self.add_document(
                    path.parts[0] if len(path.parts) > 1 else UNFILED, name, digest, content
                )
                report.added += 1
            for name in known:
                self.db.execute("DELETE FROM documents WHERE path = ?", (name,))
                report.removed += 1
            self.db.execute("DELETE FROM matters WHERE id NOT IN (SELECT matter_id FROM documents)")
        if embed:
            self.embed_missing(embed)
        report.problems = self.problems()
        return report

    def embed_missing(self, embed: Embedder, batch: int = 64) -> None:
        """Compute an embedding for each passage that has none yet."""
        while rows := self.db.execute(
            "SELECT id, text FROM passages WHERE embedding IS NULL LIMIT ?", (batch,)
        ).fetchall():
            vectors = embed([text for _, text in rows])
            with self.db:
                self.db.executemany(
                    "UPDATE passages SET embedding = ? WHERE id = ?",
                    [
                        (np.asarray(vector, dtype=np.float32).tobytes(), row[0])
                        for row, vector in zip(rows, vectors, strict=True)
                    ],
                )


_CLUTTER = frozenset({".ds_store", "thumbs.db", "desktop.ini"})


def _files(root: Path) -> Iterator[tuple[Path, str | None]]:
    """Everything under root, each with the reason if it will not be read.

    Only system clutter and Word's lock files are left out without a word.
    """
    failed: list[tuple[Path, str | None]] = []

    def could_not_list(error: OSError) -> None:
        failed.append((Path(error.filename), "this folder could not be opened"))

    for folder, subfolders, files in os.walk(root, onerror=could_not_list):
        here = Path(folder)
        for name in sorted(subfolders):
            if problem := _reason_to_skip(here / name, root):
                subfolders.remove(name)
                yield here / name, f"this folder was not read: {problem}"
        subfolders.sort()
        for name in sorted(files):
            if name.lower() in _CLUTTER or name.startswith(("~$", "._")):
                continue
            file = here / name
            problem = _reason_to_skip(file, root)
            if problem is None and not file.is_file():
                problem = "it could not be opened"
            yield file, f"was not read: {problem}" if problem else None
    yield from failed


def survey(root: Path) -> tuple[int, int]:
    """(matters, files) in a folder, from the names alone. No file is opened."""
    readable = [file.relative_to(root) for file, problem in _files(root) if problem is None]
    return len({path.parts[0] for path in readable if len(path.parts) > 1}), len(readable)


def _reason_to_skip(path: Path, root: Path) -> str | None:
    if path.name.startswith("."):
        return "it is hidden"
    try:
        if not path.resolve().is_relative_to(root):
            return "it is a link to a place outside the firm's folder"
    except (OSError, RuntimeError):
        return "it could not be opened"
    return None


_CLOUD_FOLDERS = {
    "onedrive": "OneDrive",
    "googledrive": "Google Drive",
    "google drive": "Google Drive",
    "my drive": "Google Drive",
    "dropbox": "Dropbox",
    "mobile documents": "iCloud",
}


def cloud_service(folder: Path, user: Path | None = None) -> str | None:
    """The cloud service that seems to copy this folder off the machine, or None if none was seen.

    It knows the usual services by their folder names, so None is no proof that a folder stays here.
    """
    user = (user or Path.home()).resolve()
    folder = folder.resolve()
    for part in folder.parts:
        for name, service in _CLOUD_FOLDERS.items():
            if part.lower().startswith(name):
                return service
    # macOS can sync Desktop and Documents while they keep their usual place.
    icloud = user / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
    for name in ("Documents", "Desktop"):
        if folder.is_relative_to(user / name) and os.path.lexists(icloud / name):
            return "iCloud"
    return None
