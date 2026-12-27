"""The index: one SQLite file with matters, documents, passages and their embeddings.

It only holds copies. Deleting the file loses nothing, because the firm's own files are never changed.
"""

import hashlib
import json
import sqlite3
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from k_ethical.extract import Extraction, extract, split

UNFILED = "Unfiled"
Embedder = Callable[[Sequence[str]], np.ndarray]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS matters (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    matter_id INTEGER NOT NULL REFERENCES matters(id) ON DELETE CASCADE,
    path TEXT NOT NULL UNIQUE,
    digest TEXT NOT NULL,
    problems TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS passages (
    id INTEGER PRIMARY KEY,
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

    def passages(self, ids: Sequence[int]) -> list[Passage]:
        """The passages with these ids, in the order given."""
        marks = ",".join("?" * len(ids))
        rows = self.db.execute(
            "SELECT p.id, m.name, d.path, p.locator, p.text FROM passages p"
            " JOIN documents d ON d.id = p.document_id JOIN matters m ON m.id = p.matter_id"
            f" WHERE p.id IN ({marks})",
            list(ids),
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
            for file in _files(root):
                path = file.relative_to(root)
                name = path.as_posix()
                try:
                    digest = hashlib.sha256(file.read_bytes()).hexdigest()
                except OSError as error:
                    # Not in the index any more, so say so instead of keeping an old copy.
                    content = Extraction(problems=[f"could not be opened ({error.strerror})"])
                    digest = ""
                else:
                    if known.pop(name, None) == digest:
                        report.unchanged += 1
                        continue
                    content = extract(file)
                known.pop(name, None)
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


def _files(root: Path) -> Iterable[Path]:
    """Files under root. Skips hidden and temporary files, and links that lead out of the folder."""
    for file in sorted(root.rglob("*")):
        parts = file.relative_to(root).parts
        if any(part.startswith((".", "~$")) for part in parts) or file.name == "Thumbs.db":
            continue
        if file.is_file() and file.resolve().is_relative_to(root):
            yield file
