"""Work out what a question means, and notice when it is not clear enough to search.

Nothing here answers a question. The user confirms every reading that is not their own words.
"""

import re
from collections.abc import Sequence

from k_ethical.llm import Model, ModelError
from k_ethical.search import STOPWORDS

EARLIER_SHOWN = 3
_LEANS_ON_EARLIER = re.compile(
    r"^\s*(?:and|but|or|also|so|then|what about|how about)\b"
    r"|\b(?:it|its|that|this|those|these|they|them|their|there|same)\b",
    re.I,
)
_FILLER = STOPWORDS | {"about", "also", "but", "so", "then", "same", "please", "tell", "more"}

_SYSTEM = """You rewrite a lawyer's follow-up question so that it can be understood on its own.
Use the earlier questions only to fill in what the follow-up leaves out. Add no facts and do not answer it.
Example: earlier "When was the car sold?", follow-up "and for how much?" becomes "For how much was the car sold?"
"""
_SCHEMA = {
    "type": "object",
    "properties": {"question": {"type": "string", "maxLength": 300}},
    "required": ["question"],
    "additionalProperties": False,
}


def subject(question: str) -> list[str]:
    """The words that say what the question is about."""
    return [w for w in re.findall(r"\w+", question.lower()) if w not in _FILLER]


def leans_on_earlier(question: str) -> bool:
    """Whether it seems to need an earlier question, as in "and the rent?" or "when was it sent?"."""
    return bool(_LEANS_ON_EARLIER.search(question)) or not subject(question)


def too_vague(question: str) -> bool:
    """Whether there is too little to look for, as in "why?" or "rent"."""
    return not subject(question) or len(re.findall(r"\w+", question)) == 1


def full_question(question: str, earlier: Sequence[str], model: Model | None) -> str | None:
    """The follow-up as a question of its own, or None if that cannot be done safely.

    Every word that says something must come from the user's own questions, so that the model cannot
    slip in a fact.
    """
    if model is None or not earlier:
        return None
    listed = "\n".join(f"- {q}" for q in earlier[-EARLIER_SHOWN:])
    try:
        reply = model.complete(
            _SYSTEM, f"Earlier questions:\n{listed}\n\nFollow-up: {question}", _SCHEMA
        )
    except ModelError:
        return None
    full = reply.get("question")
    if not isinstance(full, str) or too_vague(full):
        return None
    own = {word[:4] for q in (*earlier[-EARLIER_SHOWN:], question) for word in subject(q)}
    if any(word[:4] not in own for word in subject(full)):
        return None
    return " ".join(full.split())


def named_matter(question: str, matters: Sequence[tuple[int, str]]) -> tuple[int, str] | None:
    """The one matter whose parties the question names, if there is exactly one."""
    asked = {word for word in subject(question) if len(word) > 3}
    names = {
        matter: {word for word in subject(matter[1].partition("(")[0]) if len(word) > 3}
        for matter in matters
    }
    named = [
        matter
        for matter, words in names.items()
        if any(w in asked and sum(w in other for other in names.values()) == 1 for w in words)
    ]
    return named[0] if len(named) == 1 else None
