"""Look for quoted words in a text, ignoring line breaks, hyphenation, capitals and quote marks.

Texts are compared word by word. Deleting all spaces would be simpler, but then "is now here"
would match "is nowhere".
"""

import re
import unicodedata
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise

_HYPHEN = r"\-\u2010\u2011\u00ad"  # for use inside [...]
_TOKEN = re.compile(
    rf"[^\W\d_]+(?:(?:['\u2019]|[{_HYPHEN}]\s*)[^\W\d_]+)*"  # a word, also broken over two lines
    r"|\d+(?:[.,]\d+)*"
    r"|[.,;:?!%()/&$\u20b9]"
)
_NOTE = re.compile(
    r"\(\s*(?:sic|emphasis(?:\s+(?:is|was))?\s+(?:supplied|added|ours|mine|in\s+original))\s*[.:]?\s*\)",
    re.I,
)
_ELLIPSIS = re.compile(r"\.\s?\.\s?\.[\s.]*|\u2026|\*\s?\*[\s*]*|\[[^\]]*\]")
# Leaving out one of these words can turn a sentence into its opposite.
_TURNING_WORDS = frozenset(
    "not no nor never neither none cannot without unless except but however only if provided subject"
    " hardly rarely nothing nobody dont didnt doesnt cant isnt wasnt wont shouldnt".split()
)
MIN_WORDS = 3
MAX_GAP = 3000  # characters that "..." may leave out


@dataclass(frozen=True)
class Tokens:
    words: list[str]
    starts: list[int]
    ends: list[int]


def _without_notes(text: str) -> str:
    """Spaces instead of "(sic)" and "(emphasis supplied)", so that every place stays the same.

    Unlike "...", such a note leaves nothing out.
    """
    return _NOTE.sub(lambda note: " " * len(note.group()), text)


def tokens(text: str) -> Tokens:
    words, starts, ends = [], [], []
    for match in _TOKEN.finditer(_without_notes(text)):
        word = unicodedata.normalize("NFKC", match.group()).casefold()
        words.append(re.sub(rf"['\u2019{_HYPHEN}\s]", "", word))
        starts.append(match.start())
        ends.append(match.end())
    return Tokens(words, starts, ends)


def parts(quote: str) -> list[list[str]]:
    """The stretches of a quote that must appear word for word: "..." and [changes] divide them."""
    found = []
    for piece in _ELLIPSIS.split(_without_notes(quote)):
        words = tokens(piece).words
        while words and not words[-1][0].isalnum():  # closing punctuation is often the writer's
            words.pop()
        while words and not words[0][0].isalnum():
            words.pop(0)
        if words:
            found.append(words)
    return found


def keep_brackets(quote: str) -> str:
    """The quote with the words in [brackets] as ordinary words, except for a bracketed ellipsis."""
    return re.sub(r"\[([^\]]*\w[^\]]*)\]", r"\1", quote)


@dataclass(frozen=True)
class Match:
    start: int
    end: int
    left_out: tuple[str, ...]  # the source's words at each "..." of the quote

    @property
    def turns(self) -> bool:
        """Whether the quote leaves out a word that can change the meaning, such as "not"."""
        return any(word in _TURNING_WORDS for gap in self.left_out for word in tokens(gap).words)


def find(quote: str, text: str, begin: int = 0) -> Match | None:
    """Where a quote stands in a text at or after `begin`, or None.

    Every part must be there, in order and close together. A part that is too short to mean
    anything on its own still counts: leaving it out could hide a changed "not".
    """
    wanted = parts(quote)
    if sum(len(p) for p in wanted) < MIN_WORDS:
        return None
    source = tokens(text)
    joined = "\x00" + "\x00".join(source.words) + "\x00"
    offsets, total = [], 0
    for word in source.words:
        offsets.append(total)
        total += len(word) + 1

    def locate(part: list[str], after: int) -> tuple[int, int] | None:
        at = joined.find("\x00" + "\x00".join(part) + "\x00", after)
        if at < 0:
            return None
        index = bisect_right(offsets, at) - 1
        return index, index + len(part)

    first_token = next((i for i, s in enumerate(source.starts) if s >= begin), None)
    if first_token is None:
        return None
    search_from = offsets[first_token]
    while first := locate(wanted[0], search_from):
        spans = [first]
        for part in wanted[1:]:
            following = locate(part, offsets[spans[-1][1] - 1] + 1)
            if following is None:
                break
            spans.append(following)
        gaps = [source.starts[b[0]] - source.ends[a[1] - 1] for a, b in pairwise(spans)]
        if len(spans) == len(wanted) and all(gap <= MAX_GAP for gap in gaps):
            left_out = tuple(
                text[source.ends[a[1] - 1] : source.starts[b[0]]] for a, b in pairwise(spans)
            )
            return Match(source.starts[first[0]], source.ends[spans[-1][1] - 1], left_out)
        search_from = offsets[first[0]] + 1
    return None


def closest(quote: str, text: str) -> tuple[int, int] | None:
    """The stretch of text that shares the most words with a quote, to show beside it."""
    wanted = Counter(word for part in parts(quote) for word in part)
    size = sum(wanted.values())
    source = tokens(text)
    if not size or len(source.words) < size:
        return None
    window: Counter[str] = Counter()
    shared = best = best_end = 0
    for end, word in enumerate(source.words):
        window[word] += 1
        shared += window[word] <= wanted[word]
        if end >= size:
            old = source.words[end - size]
            shared -= window[old] <= wanted[old]
            window[old] -= 1
        if shared > best:
            best, best_end = shared, end
    if best < size * 0.6:
        return None
    return source.starts[max(0, best_end - size + 1)], source.ends[best_end]
