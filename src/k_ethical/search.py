"""Find passages by words and by meaning, inside the chosen matters only."""

import re
from collections.abc import Callable, Sequence
from functools import lru_cache

import numpy as np

from k_ethical import settings
from k_ethical.store import Embedder, Passage, Store

QueryEmbedder = Callable[[str], np.ndarray]
CANDIDATES = 50
_RANK_OFFSET = 60  # the usual constant for merging rankings: softens the lead of the top ranks

STOPWORDS = frozenset(
    "a an and any are as at be been by can could did do does for from had has have how i in into is"
    " it its me my of on or our shall should than that the their there these they this those to"
    " under was we were what when where which who whom whose why will with would you your".split()
)


def search(
    store: Store,
    query: str,
    matters: Sequence[int] | None = None,
    limit: int = 10,
    embed: QueryEmbedder | None = None,
) -> list[Passage]:
    """The best passages for a query, best first.

    `matters` limits the search to those matter ids; None means all. The limit is part of each
    database query, so a passage from another matter is never even a candidate.
    Text in "double quotes" is matched as a phrase, ignoring punctuation and word endings.
    """
    if matters is not None and not matters:
        return []
    phrases = [p for p in re.findall(r'["\u201c]([^"\u201c\u201d]+)["\u201d]', query) if _words(p)]
    vector = embed(query) if embed and not phrases else None
    with store.one_moment():
        rankings = [_by_words(store, query, phrases, matters)]
        if vector is not None:
            rankings.append(_by_meaning(store, vector, matters))
        scores: dict[int, float] = {}
        for ranking in rankings:
            for rank, passage_id in enumerate(ranking):
                scores[passage_id] = scores.get(passage_id, 0.0) + 1 / (_RANK_OFFSET + rank)
        best = sorted(scores, key=lambda i: (-scores[i], i))[:limit]
        return store.passages(best, matters)


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text)


def _where(matters: Sequence[int] | None) -> tuple[str, list[int]]:
    if matters is None:
        return "", []
    return f" AND p.matter_id IN ({','.join('?' * len(matters))})", list(matters)


def _by_words(
    store: Store, query: str, phrases: list[str], matters: Sequence[int] | None
) -> list[int]:
    # Every word is quoted, so nothing the user types is read as FTS5 syntax.
    if phrases:
        match = " AND ".join(f'"{" ".join(_words(p))}"' for p in phrases)
    else:
        words = _words(query)
        useful = [w for w in words if w.lower() not in STOPWORDS] or words
        if not useful:
            return []
        match = " OR ".join(f'"{w}"' for w in useful)
    condition, values = _where(matters)
    rows = store.db.execute(
        "SELECT p.id FROM passages_fts f JOIN passages p ON p.id = f.rowid"
        f" WHERE passages_fts MATCH ?{condition} ORDER BY bm25(passages_fts), p.id LIMIT ?",
        [match, *values, CANDIDATES],
    )
    return [row[0] for row in rows]


def _by_meaning(store: Store, vector: np.ndarray, matters: Sequence[int] | None) -> list[int]:
    condition, values = _where(matters)
    rows = store.db.execute(
        f"SELECT p.id, p.embedding FROM passages p WHERE p.embedding IS NOT NULL{condition}", values
    ).fetchall()
    if not rows:
        return []
    matrix = np.frombuffer(b"".join(row[1] for row in rows), dtype=np.float32)
    # The model returns vectors of length 1, so the dot product is the cosine similarity.
    similarity = matrix.reshape(len(rows), -1) @ np.asarray(vector, dtype=np.float32)
    return [rows[i][0] for i in np.argsort(-similarity, kind="stable")[:CANDIDATES]]


@lru_cache(maxsize=1)
def _model(download: bool):
    import onnxruntime

    # It runs the search model and reports its use. On Windows only this call switches that off, on
    # other systems the setting in settings.py does.
    onnxruntime.disable_telemetry_events()
    from fastembed import TextEmbedding
    from loguru import logger

    logger.disable("fastembed")  # the app itself says when the model is missing
    return TextEmbedding(
        settings.EMBED_MODEL,
        cache_dir=str(settings.models_dir() / "embed"),
        local_files_only=not download,
    )


def load_embedder(download: bool = False) -> tuple[Embedder, QueryEmbedder] | None:
    """Functions that embed passages and a question, or None if the model is not installed.

    Only `k-ethical setup` passes download=True. Otherwise the network is never used.
    """
    try:
        model = _model(download)
    except Exception:
        if download:
            raise
        return None
    return (
        lambda texts: np.array(list(model.embed(list(texts)))),
        lambda text: next(iter(model.query_embed(text))),
    )
