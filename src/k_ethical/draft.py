"""Read a draft: which cases it cites, and which quotes go with them.

Whatever looks like a citation or a quote and cannot be read is returned too, so that it can be
listed for the lawyer.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass

from k_ethical.cases import neutral, scr


@dataclass
class Citation:
    """A case as the draft cites it: names, and one or more numbers for the same case.

    The kind of a number is "neutral" (INSC), "scr", "sc" (another report of Supreme Court cases),
    "high court", or "unknown" (a report that has cases of several courts).
    """

    start: int
    end: int
    left: str
    right: str
    numbers: list[tuple[str, str, int]]  # (kind, normal form, year)

    @property
    def names(self) -> bool:
        return bool(self.left and self.right)


@dataclass(frozen=True)
class Quote:
    text: str
    owner: int | None  # index of the citation that it goes with
    problem: str | None = None  # why it has no owner


_Y = r"((?:19|20)\d{2})"
_S = r"\s{0,3}"
_VOLUME = rf"(?:\(?\d{{1,2}}\)?{_S})?"
_SUPP = rf"(?:\(?Supp\.?\)?{_S})?"
_TOPIC = rf"(?:\([A-Za-z&. ]{{1,20}}\){_S})?"
_COURT = rf"(?:{_S}\((SC|S\.C\.|P\s?&\s?H|DB|FB|[A-Z][A-Za-z&. ]{{1,20}})\))?"
_HIGH_COURTS = (
    r"(?:P\s?&\s?H|Punjab|Punj|Pun|Delhi|Del|Bombay|Bom|Calcutta|Cal|Madras|Mad|Allahabad|All|Karnataka|Kar|Kant|"
    r"Kerala|Ker|Gujarat|Guj|Rajasthan|Raj|Patna|Pat|Orissa|Ori|MP|M\.P|AP|A\.P|HP|H\.P|J\s?&\s?K|Gauhati|Gau|"
    r"Jhar|Chh|Utt|Tri|Mani|Megh|Sikk|TS|Telangana|NCLAT|NCLT|ITAT|CESTAT)"
)
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("neutral", re.compile(rf"\b{_Y}{_S}:?{_S}INSC{_S}:?{_S}(\d+)\b", re.I)),
    ("high court", re.compile(rf"\b{_Y}{_S}:{_S}[A-Z]{{2,6}}(?:-[A-Z]+)?{_S}:{_S}\d+(?:-[A-Z]+)?\b")),
    ("high court", re.compile(rf"\b{_Y}{_S}SCC{_S}OnLine{_S}{_HIGH_COURTS}\b\.?{_S}\d+", re.I)),
    ("high court", re.compile(rf"\bA\.?I\.?R\.?{_S}[\[(]?{_Y}[\])]?{_S}{_HIGH_COURTS}\b\.?{_S}\d+", re.I)),
    ("sc", re.compile(rf"\b{_Y}{_S}SCC{_S}OnLine{_S}SC{_S}\d+", re.I)),
    ("sc", re.compile(rf"\bMANU/SC/\d+/{_Y}", re.I)),
    ("high court", re.compile(rf"\bMANU/[A-Z]{{2}}/\d+/{_Y}", re.I)),
    ("sc", re.compile(rf"\b{_Y}{_S}LiveLaw{_S}\(SC\){_S}\d+", re.I)),
    ("high court", re.compile(rf"\b{_Y}{_S}LiveLaw{_S}\([A-Za-z&]+\){_S}\d+", re.I)),
    ("scr", re.compile(
        rf"[\[(]?\b{_Y}[\])]?{_S}(Supp\.?{_S})?\(?(\d{{1,2}})?\)?{_S}(Supp\.?{_S})?S\.?\s?C\.?\s?R\.?{_S}(\d+)", re.I)),
    ("sc", re.compile(rf"[\[(]?\b{_Y}[\])]?{_S}{_SUPP}{_VOLUME}{_SUPP}S\.?C\.?C\.?{_S}{_TOPIC}\d+", re.I)),
    ("sc", re.compile(
        rf"\bA\.?I\.?R\.?{_S}[\[(]?{_Y}[\])]?{_S}(?:S\.?\s?C\.?(?:W\.?)?|Supreme\s+Court){_S}\d+", re.I)),
    ("sc", re.compile(rf"\bJ\.?T\.?{_S}[\[(]?{_Y}[\])]?{_S}{_VOLUME}(?:SC)?{_S}\d+", re.I)),
    ("sc", re.compile(rf"[\[(]?\b{_Y}[\])]?{_S}{_VOLUME}(?:SCALE|JT){_S}(?:\(?SC\)?{_S})?\d+", re.I)),
    # Any other report: year, perhaps a volume, an abbreviation with two capitals, a page.
    ("unknown", re.compile(
        rf"[\[(]?\b{_Y}[\])]?{_S}{_VOLUME}{_SUPP}(?!(?:INR|USD|AD|BC|AM|PM)\b)"
        rf"[A-Z][A-Za-z]{{0,8}}\.?\s?[A-Z][A-Za-z]{{0,8}}\.?(?:\s?[A-Z]\.?){{0,3}}{_S}{_TOPIC}\d+\b{_COURT}")),
]  # fmt: skip

# A capital "V." after another initial belongs to a name, as in "S. V. Reddy".
_VERSUS = re.compile(
    r"\s-?\s?(?:(?i:v\.?\s?/\s?s|v\.?s|versus)|v|(?<!\s[A-Z]\.\s)V)\b\.?\s?-?(?:\s+|(?<=\.)(?=[A-Z]))"
)
# A full stop ends a name, except after initials and short forms such as "Ltd." and "Ors."
_WORD = r"(?:(?:[A-Z]\.\s?)*[A-Z]\.(?=\W|$)|(?:[A-Z]\.\s?)+[A-Z]\b|[A-Z@&(][\w'\u2019&@/()-]{0,5}\.\)?|[A-Z0-9@&(][\w'\u2019&@/()-]*)"
_LEFT = re.compile(rf"(?:(?:{_WORD}|of|and|the),?\s+)*{_WORD}$")
_RIGHT = re.compile(rf"^{_WORD}(?:,?\s+(?:{_WORD}|(?:of|and|the|by|for|through)(?=\s+{_WORD})))*")
_FOOTNOTE_NUMBER = re.compile(r"^.*(?:^|\s)\d+\.?\s+(?=\S)", re.S)
_LEAD_IN = re.compile(
    r"^(?:(?:In|See|Also|The|Case|Matter|Of|And|By|For|Through|As|Relying|On|Per|Cf\.?|Further|Reliance|Refer|To|"
    r"Following|Held|Court|Supreme|Hon'ble|Judgment|Decision)\s+)+", re.I)  # fmt: skip
_BETWEEN = re.compile(r"[\s,;:=()\[\]/-]*(?:and|or|also)?[\s,;:=()\[\]/-]*")

MIN_QUOTE_WORDS = 3
MAX_QUOTE = 6000
QUOTE_REACH = 1500


def tidy(text: str) -> str:
    """Give all kinds of spaces one form. Also keeps the patterns above fast on odd input."""
    return re.sub(r"[^\S\n]+", " ", re.sub(r"\n\s*\n+", "\n\n", text))


# --- citations ---


def find_citations(text: str) -> list[Citation]:
    numbers: list[tuple[int, int, tuple[str, str, int]]] = []
    taken = bytearray(len(text))
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(text):
            if any(taken[match.start() : match.end()]):
                continue  # already read by an earlier, more exact pattern
            taken[match.start() : match.end()] = b"\x01" * (match.end() - match.start())
            numbers.append((match.start(), match.end(), _number(kind, match)))
    numbers.sort()
    found: list[Citation] = []
    for start, end, number in numbers:
        if found and _same_case(found[-1], number, text[found[-1].end : start]):
            found[-1].numbers.append(number)
            found[-1].end = end
            continue
        begin = found[-1].end if found else 0
        name_start, left, right = _names_before(text, max(begin, start - 300), start)
        found.append(Citation(name_start, end, left, right, [number]))
    found += _names_without_number(text, found)
    return sorted(found, key=lambda c: c.start)


def _number(kind: str, match: re.Match[str]) -> tuple[str, str, int]:
    year = int(match.group(1))
    if kind == "neutral":
        return kind, neutral(year, match.group(2)), year
    if kind == "scr":
        _, before, volume, after, page = match.groups()
        return kind, scr(year, bool(before or after), volume, page), year
    if kind == "unknown" and match.group(2):
        court = match.group(2).replace(".", "").upper()
        kind = "sc" if court == "SC" else "high court"
    return kind, " ".join(match.group().split()), year


def _same_case(citation: Citation, number: tuple[str, str, int], between: str) -> bool:
    """Whether a number is one more report of the case before it, and not the next case.

    One case has one number in each report, so a second number of the same kind is another case.
    """
    if not _BETWEEN.fullmatch(between):
        return False
    if re.search(r"\w", between):  # "and", "or", "also"
        return False
    kind, form, year = number
    if any(_report(form) == _report(other) for _, other, _ in citation.numbers):
        return False
    if (kind == "high court") != (citation.numbers[-1][0] == "high court"):
        return False
    return ";" not in between or abs(year - citation.numbers[0][2]) <= 1


def _report(form: str) -> str:
    return re.sub(r"[^A-Z]", "", re.sub(r"Supp\.?", "", form).upper())


def _names_before(text: str, begin: int, end: int) -> tuple[int, str, str]:
    """The party names that stand directly before a number: (where they start, left, right)."""
    window = text[begin:end]
    splits = list(_VERSUS.finditer(window))
    if not splits:
        return end, "", ""
    middle = splits[-1]
    right = _RIGHT.match(window[middle.end() :])
    after = window[middle.end() + (right.end() if right else 0) :]
    if not right or re.search(
        r"\w{2,}", re.sub(r"\b(?:reported|in|as|at|being|dated)\b", "", after)
    ):
        return end, "", ""  # other words stand between these names and the number
    return _names(window, middle, right, begin) or (end, "", "")


def _names(window: str, middle: re.Match, right: re.Match, offset: int):
    left = _LEFT.search(window[: middle.start()])
    if not left:
        return None
    name = _LEAD_IN.sub("", _FOOTNOTE_NUMBER.sub("", left.group()))
    start = offset + left.end() - len(name)
    return (start, name.strip(" ,"), right.group().strip(" ,")) if name else None


def _names_without_number(text: str, found: list[Citation]) -> Iterable[Citation]:
    """Cases that are named but have no number, so that they are not passed over in silence."""
    for middle in _VERSUS.finditer(text):
        if any(c.start <= middle.start() < c.end for c in found):
            continue
        right = _RIGHT.match(text[middle.end() : middle.end() + 200])
        begin = max(0, middle.start() - 200)
        window = text[begin : middle.end() + 1]
        local = _VERSUS.search(window, middle.start() - begin)
        names = _names(window, local, right, begin) if right and local else None
        if names:
            end = middle.end() + right.end()
            if text[end - 1] == "." and re.search(r"[a-z]{4,}\.$", right.group()):
                end -= 1  # the end of the sentence, not of a short form
            yield Citation(names[0], end, names[1], names[2], [])


# --- quotes ---

_BEFORE_CASE = re.compile(
    r"[\s)\]:,\u2013\u2014-]*(?:\.?\s*[(\[]\s*)?"
    r"(?:\.?\s*(?:(?:as\s+)?(?:held|observed|laid down|stated|reported)\s+(?:in|by)|see(?:\s+also)?|vide|per|refer(?:\s+to)?)\s+)?"
    r"(?:the\s+(?:case|matter)\s+of\s+)?",
    re.I,
)
_SHORT_REFERENCE = re.compile(
    r"((?:[A-Z][\w.&'-]*\s+){1,5})(?:\(?\s*supra\s*\)?)|((?:[A-Z][\w.&-]*\s?){1,5})['\u2019]s?\s+case\b"
)
_OTHER_SOURCE = re.compile(
    r"\b(?:sections?|articles?|rules?|clauses?|the\s+act|regulations?|order\s+[IVXL\d]+)\b[^.\n]{0,80}"
    r"\b(?:reads?|provides?|states?|says|lays\s+down|runs|defines?)\b[^.\n]{0,40}$|\bHigh\s+Court\b[^.\n]{0,80}$",
    re.I,
)
_UNMARKED = re.compile(
    r"\b(?:held|observed|stated|ruled|laid\s+down|noted|said|follows|under)\b[^.:\n\"\u201c]{0,80}:[\s-]*\n\s*"
    r"(?![\s\"\u201c\u2018'])(\S[^\n]{40,300})"
)
_DEFINITION = re.compile(r"(?:\((?:hereinafter[^()]{0,60}|the\s+)?|\b(?:called|referred to as))\s*$", re.I)  # fmt: skip


def find_quotes(text: str, citations: list[Citation]) -> list[Quote]:
    """Every quote in the draft, each with the citation that it goes with if that is clear.

    A quote belongs to the case that directly follows it, as in `"..." (A v. B, 2024 INSC 1)`, and
    otherwise to the last one named before it. If something else was named in between, such as
    another case "(supra)" or a section of an Act, it is left to the lawyer.
    """
    quotes = []
    for start, end, inner, problem in _quoted(text):
        quote = " ".join(inner.split())
        if problem:
            quotes.append(Quote(quote[:300], None, problem))
            continue
        if len(re.findall(r"\w+", quote)) < MIN_QUOTE_WORDS or _DEFINITION.search(
            text[:start][-80:]
        ):
            continue
        quotes.append(Quote(quote, *_owner(text, start, end, citations)))
    for match in _UNMARKED.finditer(text):
        if not any(start <= match.start(1) < end for start, end, _, _ in _quoted(text)):
            words = " ".join(match.group(1).split())
            quotes.append(
                Quote(words, None, "This may be a quote without quote marks. It was not checked.")
            )
    return quotes


def _owner(text: str, start: int, end: int, citations: list[Citation]):
    following = next((i for i, c in enumerate(citations) if c.start >= end), None)
    if following is not None and _BEFORE_CASE.fullmatch(text[end : citations[following].start]):
        return following, None
    before = [i for i, c in enumerate(citations) if c.end <= start]
    if not before:
        return None, "The draft names no case near this quote."
    last = citations[before[-1]]
    between = text[last.end : start]
    if len(between) > QUOTE_REACH:
        return None, "The draft names no case near this quote."
    references = list(_SHORT_REFERENCE.finditer(between))
    if references:
        words = set(re.findall(r"[a-z]{3,}", (references[-1][1] or references[-1][2]).lower()))
        words -= {"the", "court", "high", "supreme", "hon", "ble", "case", "and"}
        named = [
            i for i in before
            if words and words <= set(re.findall(r"[a-z]{3,}", f"{citations[i].left} {citations[i].right}".lower()))
        ]  # fmt: skip
        if not named:
            return (
                None,
                "The draft seems to take this quote from a case that it names only in short.",
            )
        return named[-1], None
    if _OTHER_SOURCE.search(between):
        return (
            None,
            "The draft seems to take this quote from a law or a High Court, not from the case before it.",
        )
    return before[-1], None


def _quoted(text: str) -> list[tuple[int, int, str, str | None]]:
    """(start, end, words, problem) for each stretch in quote marks."""
    found = [*_curly(text), *_straight(text)]
    covered = [(start, end) for start, end, _, _ in found]
    single = r"(?<!\w)\u2018((?:[^\u2018\u2019]|\u2019(?=\w)){10,3000})\u2019(?!\w)|(?<!\w)'((?:[^'\n]|'(?=\w)){10,3000})'(?!\w)"
    for match in re.finditer(single, text):
        if not any(start <= match.start() < end for start, end in covered):
            found.append((match.start(), match.end(), match.group(1) or match.group(2), None))
    return sorted(found)


_UNCLOSED = "A quote mark here has no partner, so this quote was not checked."


def _curly(text: str) -> Iterable[tuple[int, int, str, str | None]]:
    """Quotes in curly marks. Outer marks count; each new paragraph of a long quote may open again."""
    depth, start = 0, 0
    for mark in re.finditer("[\u201c\u201d]", text):
        at = mark.start()
        if mark.group() == "\u201c":
            new_paragraph = text[:at].rstrip(" ").endswith("\n") or at == 0
            if depth and at - start > MAX_QUOTE:
                yield start, start + 1, text[start + 1 : start + 300], _UNCLOSED
                depth = 0
            if depth == 0:
                depth, start = 1, at
            elif not new_paragraph:
                depth += 1
        elif depth:
            depth -= 1
            if depth == 0:
                yield start, at + 1, _inner(text[start + 1 : at]), None
        else:
            yield at, at + 1, text[max(0, at - 200) : at], _UNCLOSED
    if depth:
        yield start, len(text), text[start + 1 : start + 300], _UNCLOSED


def _inner(quote: str) -> str:
    return re.sub("[\u201c\u201d]", " ", quote)


def _straight(text: str) -> Iterable[tuple[int, int, str, str | None]]:
    """Quotes in straight marks, which look the same at both ends. A mark after a digit is inches."""
    marks = [m.start() for m in re.finditer('"', text)]
    start: int | None = None
    for at in marks:
        opens = (at == 0 or not (text[at - 1].isalnum() or text[at - 1] in ".,;:!?)]")) and (
            at + 1 < len(text) and not text[at + 1].isspace()
        )
        if start is None:
            if opens:
                start = at
            elif not text[at - 1].isdigit():
                yield at, at + 1, text[max(0, at - 200) : at], _UNCLOSED
        elif opens and re.search(r"\n\s*$", text[:at][-5:]):
            continue  # a new paragraph of the same quote
        elif opens:
            yield start, start + 1, text[start + 1 : at][:300], _UNCLOSED
            start = at
        else:
            yield start, at + 1, text[start + 1 : at].replace('"', " "), None
            start = None
    if start is not None:
        yield start, len(text), text[start + 1 : start + 300], _UNCLOSED
