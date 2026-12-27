"""Check the Supreme Court citations and quotes in a draft against the public data.

Code gathers the facts for each citation in an `Evidence`, and `decide_result` turns them into one
of five results. No AI is involved.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from enum import StrEnum
from typing import Literal

from k_ethical import quotes
from k_ethical.cases import Case, Cases, neutral, scr


class Result(StrEnum):
    QUOTE_FOUND = "Quote found"
    CASE_FOUND = "Case found, quote not checked"
    MISMATCH = "Mismatch"
    NOT_IN_INDEX = "Not in our index"
    COULD_NOT_CHECK = "Could not check"


@dataclass(frozen=True)
class Evidence:
    """What code found out about one citation and, if there is one, the quote that goes with it."""

    covered: bool
    """False for a High Court or tribunal citation: our data has only the Supreme Court."""

    matched_by: Literal["citation", "names", "several", None]
    """citation: its INSC or S.C.R. number is in our data.
    names: the number cannot be looked up (SCC, AIR), but exactly one case fits the names and year.
    several: more than one case fits.
    None: nothing fits."""

    names_agree: bool | None
    """Whether the draft's party names fit the matched case. None: the draft gives no names."""

    numbers_agree: bool
    """False if the draft gives two numbers, such as INSC and S.C.R., that are not the same case."""

    quote: Literal["judgment", "headnote", "unclear", "missing", "no text", None]
    """judgment: the words are in the judgment itself.
    headnote: only in the summary written by the law report's editors.
    unclear: found, but we cannot tell which of the two it is in.
    missing: we hold the text and the words are not in it.
    no text: we do not hold the text of this case.
    None: the draft quotes nothing here."""


def decide_result(evidence: Evidence) -> Result:
    """The rule at the heart of the product: which result does a lawyer see for these facts?"""
    # TODO(human): return the right Result for this evidence
    raise NotImplementedError


@dataclass
class Finding:
    """One line of the report."""

    cited: str
    quote: str | None
    result: Result
    evidence: Evidence | None = None
    case: str | None = None
    place: str | None = None
    source_text: str | None = None
    notes: list[str] = field(default_factory=list)


@dataclass
class Citation:
    """A case as the draft cites it: names, and one or more numbers for the same case."""

    start: int
    end: int
    left: str
    right: str
    numbers: list[tuple[str, str, int]]  # (kind, normal form, year)

    @property
    def names(self) -> bool:
        return bool(self.left and self.right)


# --- reading the draft ---

_YEAR = r"[\[(]?\s*((?:19|20)\d{2})\s*[\])]?"
_HIGH_COURTS = (
    r"P\s?&\s?H|Punj|Pun|Del|Bom|Cal|Mad|All|Kar|Kant|Ker|Guj|Raj|Pat|Ori|MP|M\.P|AP|A\.P|HP|H\.P|J&K|Gau|"
    r"Jhar|Chh|Utt|Tri|Mani|Megh|Sikk|TS|Telangana|NCLAT|NCLT|ITAT|CESTAT"
)
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("neutral", re.compile(r"\b((?:19|20)\d{2})\s*:?\s*INSC\s*:?\s*(\d+)\b", re.I)),
    ("high court", re.compile(r"\b((?:19|20)\d{2})\s*:\s*[A-Z]{2,6}(?:-[A-Z]+)?\s*:\s*\d+(?:-[A-Z]+)?\b")),
    ("high court", re.compile(rf"\b((?:19|20)\d{{2}})\s*SCC\s*OnLine\s*(?:{_HIGH_COURTS})\.?\s*\d+", re.I)),
    ("high court", re.compile(rf"\bAIR\s*{_YEAR}\s*(?:{_HIGH_COURTS})\.?\s*\d+", re.I)),
    ("other", re.compile(r"\b((?:19|20)\d{2})\s*SCC\s*OnLine\s*SC\s*\d+", re.I)),
    ("scr", re.compile(
        r"[\[(]\s*((?:19|20)\d{2})\s*[\])]\s*(Supp\.?\s*)?\(?(\d{1,2})?\)?\s*(Supp\.?\s*)?S\.?\s?C\.?\s?R\.?\s*(\d+)", re.I)),
    ("other", re.compile(
        r"[\[(]?\s*\b((?:19|20)\d{2})\s*[\])]?\s*(?:Supp\.?\s*)?\(?\d{0,2}\)?\s*(?:Supp\.?\s*)?S\.?C\.?C\.?\s*(?:\((?:Cri|L&S|Civ|Tax)\)\s*)?\d+", re.I)),
    ("other", re.compile(rf"\bA\.?I\.?R\.?\s*{_YEAR}\s*S\.?\s?C\.?(?:W\.?)?\s*\d+", re.I)),
    ("other", re.compile(
        r"[\[(]?\s*\b((?:19|20)\d{2})\s*[\])]?\s*\(?\d{0,2}\)?\s*(?:SCALE|JT|RCR|PLR|SLT|Cri\.?\s?L\.?J\.?|LawHerald|ACJ|SCT)"
        r"\s*(?:\([A-Za-z&. ]+\)\s*)?\d+", re.I)),
]  # fmt: skip
_VERSUS = re.compile(r"\s(?:v|vs|versus)\b\.?\s", re.I)
# A full stop ends a name, except after initials and short forms such as "Ltd." and "Ors."
_WORD = r"(?:(?:[A-Z]\.)+[A-Z]?|[A-Z@&(][\w'\u2019&@/()-]{0,4}\.|[A-Z0-9@&(][\w'\u2019&@/()-]*)"
_LEFT = re.compile(rf"(?:(?:{_WORD}|of|and|the),?\s+)*{_WORD}$")
_RIGHT = re.compile(rf"^{_WORD}(?:,?\s+(?:{_WORD}|(?:of|and|the|by|for|through)(?=\s+{_WORD})))*")
_FOOTNOTE_NUMBER = re.compile(r"^.*(?:^|\s)\d+\.?\s+(?=\S)", re.S)
_LEAD_IN = re.compile(
    r"^(?:(?:In|See|Also|The|Case|Matter|Of|And|By|For|Through|As|Relying|On|Per|Cf\.?|Further|Reliance|Refer|To|"
    r"Following|Held|Court|Supreme|Hon'ble|Judgment|Decision)\s+)+", re.I)  # fmt: skip
_QUOTE = re.compile(r"\u201c([^\u201c\u201d]+)\u201d|\"([^\"]+)\"")
MIN_QUOTE_WORDS = 5
QUOTE_REACH = 1500


def find_citations(text: str) -> list[Citation]:
    numbers: list[tuple[int, int, tuple[str, str, int]]] = []
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(text):
            if any(match.start() < end and start < match.end() for start, end, _ in numbers):
                continue  # already read by an earlier, more exact pattern
            numbers.append((match.start(), match.end(), _number(kind, match)))
    numbers.sort()
    found: list[Citation] = []
    for start, end, number in numbers:
        if found and re.fullmatch(
            r"[\s,;:=()\[\]/-]*(?:and|or|also)?[\s,;:=()\[\]/-]*", text[found[-1].end : start]
        ):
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
    return kind, " ".join(match.group().split()), year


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
    return (start, name.strip(" ,"), right.group().strip(" ,(")) if name else None


def _names_without_number(text: str, found: list[Citation]) -> Iterable[Citation]:
    """Cases that are named but have no number, so that they are not passed over in silence."""
    for middle in _VERSUS.finditer(text):
        if any(c.start <= middle.start() < c.end for c in found):
            continue
        right = _RIGHT.match(text[middle.end() : middle.end() + 200])
        begin = max(0, middle.start() - 200)
        window = text[begin : middle.end()]
        local = re.compile(_VERSUS.pattern, re.I).search(window, middle.start() - begin)
        names = _names(window, local, right, begin) if right and local else None
        if names:
            yield Citation(names[0], middle.end() + right.end(), names[1], names[2], [])


def attach_quotes(text: str, citations: list[Citation]) -> tuple[dict[int, list[str]], list[str]]:
    """Give each quote to a citation: {index of the citation: quotes}, and quotes that have none.

    A quote belongs to the citation that directly follows it, as in `"..." (A v. B, 2024 INSC 1)`,
    and otherwise to the last one before it.
    """
    owned: dict[int, list[str]] = {}
    loose = []
    for match in _QUOTE.finditer(text):
        quote = " ".join((match.group(1) or match.group(2)).split())
        if len(re.findall(r"\w+", quote)) < MIN_QUOTE_WORDS:
            continue
        following = next((i for i, c in enumerate(citations) if c.start >= match.end()), None)
        if following is not None and not re.fullmatch(
            r"[\s(\[:,\u2013\u2014-]*", text[match.end() : citations[following].start]
        ):
            following = None
        before = [
            i for i, c in enumerate(citations)
            if c.end <= match.start() and match.start() - c.end <= QUOTE_REACH
        ]  # fmt: skip
        owner = following if following is not None else (before[-1] if before else None)
        if owner is None:
            loose.append(quote)
        else:
            owned.setdefault(owner, []).append(quote)
    return owned, loose


# --- comparing names ---

_NOISE = frozenset(
    "the of and by for in on to at a an or ors anr others another other etc ms m s mr mrs smt shri sri km kumari dr"
    " ltd limited pvt private co company corp corporation inc llp through thr lrs lr dead rep represented no nos"
    " its his her secretary versus v vs".split()
)
_SHORT_FORMS = {
    "uoi": "union india",
    "govt": "government",
    "comm": "commissioner",
    "commr": "commissioner",
}


def name_words(name: str) -> list[str]:
    name = re.sub(
        r"(?<![\w/])(?:\w\.\s?)+(?=\W|$|\w\b)",
        lambda m: re.sub(r"[.\s]", "", m.group()) + " ",
        name,
    )
    words = re.findall(r"[a-z0-9]+", re.sub(r"['\u2019]", "", name.lower()))
    words = " ".join(_SHORT_FORMS.get(w, w) for w in words).split()
    return [w for w in words if w not in _NOISE and len(w) > 1]


def same_party(cited: str, actual: str) -> bool:
    """Whether every word of a cited name is in the actual one. Allows for small spelling differences."""
    wanted, have = name_words(cited), name_words(actual)
    return bool(wanted) and all(any(_same_word(w, h) for h in have) for w in wanted)


def _same_word(a: str, b: str) -> bool:
    if a == b:
        return True
    return min(len(a), len(b)) >= 7 and SequenceMatcher(None, a, b).ratio() >= 0.88


def names_fit(citation: Citation, case: Case) -> bool | None:
    if not citation.names:
        return None
    return (
        same_party(citation.left, case.petitioner) and same_party(citation.right, case.respondent)
    ) or (  # an appeal can list the parties the other way round
        same_party(citation.left, case.respondent) and same_party(citation.right, case.petitioner)
    )


# --- checking ---


def check(text: str, cases: Cases) -> list[Finding]:
    """Check every citation in a draft, in the order in which they appear."""
    citations = find_citations(text)
    owned, loose = attach_quotes(text, citations)
    findings = []
    for index, citation in enumerate(citations):
        cited = " ".join(text[citation.start : citation.end].split())
        for quote in owned.get(index) or [None]:
            findings.append(_check_one(cited, citation, quote, cases))
    for quote in loose:
        findings.append(Finding("(no case named near this quote)", quote, Result.COULD_NOT_CHECK))
    return findings


def _check_one(cited: str, citation: Citation, quote: str | None, cases: Cases) -> Finding:
    case, matched_by, numbers_agree, notes = _match(citation, cases)
    kinds = {kind for kind, _, _ in citation.numbers}
    place = source_text = None
    where = None
    if quote:
        where = "no text"
        judgment = cases.judgment(case) if case else None
        if judgment:
            where, span = _find_quote(quote, judgment.text, judgment.start)
            if span:
                place = f"S.C.R. page {judgment.page_at(span[0])}"
                source_text = " ".join(judgment.text[span[0] : span[1]].split())
    evidence = Evidence(
        covered="high court" not in kinds,
        matched_by=matched_by,
        names_agree=names_fit(citation, case) if case else None,
        numbers_agree=numbers_agree,
        quote=where,
    )
    return Finding(
        cited=cited,
        quote=quote,
        result=decide_result(evidence),
        evidence=evidence,
        case=f"{case.title}, {case.citation}" if case else None,
        place=place,
        source_text=source_text,
        notes=notes + _explain(evidence),
    )


def _match(citation: Citation, cases: Cases):
    """(case, how it matched, whether the numbers agree, notes)"""
    exact = [(kind, number) for kind, number, _ in citation.numbers if kind in ("neutral", "scr")]
    hits = [
        cases.by_neutral(number) if kind == "neutral" else cases.by_scr(number)
        for kind, number in exact
    ]
    known = [case for found in hits for case in found]
    if known:
        # A few numbers are shared by several cases in the data; prefer one whose names fit.
        case = next((c for c in known if names_fit(citation, c)), known[0])
        agree = all(
            number == (case.neutral if kind == "neutral" else case.scr)
            or (kind == "neutral" and not case.neutral)
            for kind, number in exact
        )
        return case, "citation", agree, []
    if exact or not citation.names or any(k == "high court" for k, _, _ in citation.numbers):
        return None, None, True, []
    words = name_words(citation.left) + name_words(citation.right)
    fitting = [c for c in cases.by_words(words) if names_fit(citation, c)]
    if citation.numbers:
        year = citation.numbers[0][2]  # a report can appear a year or two after the decision
        fitting = [
            c for c in fitting if c.decided[:4].isdigit() and 0 <= year - int(c.decided[:4]) <= 2
        ]
    if len(fitting) == 1:
        return fitting[0], "names", True, []
    if fitting:
        some = "; ".join(f"{c.title}, {c.citation}" for c in fitting[:5])
        return (
            None,
            "several",
            True,
            [f"{len(fitting)} cases have these names, for example: {some}"],
        )
    return None, None, True, []


def _find_quote(quote: str, text: str, start: int | None):
    if start is None:
        span = quotes.find(quote, text)
        return ("unclear", span) if span else ("missing", quotes.closest(quote, text))
    if span := quotes.find(quote, text, begin=start):
        return "judgment", span
    if span := quotes.find(quote, text[:start]):
        return "headnote", span
    return "missing", quotes.closest(quote, text)


def _explain(evidence: Evidence) -> list[str]:
    notes = []
    if not evidence.covered:
        notes.append("Our data has only Supreme Court cases.")
    if evidence.names_agree is False:
        notes.append("The draft's party names differ from the case with this number.")
    if evidence.names_agree is None and evidence.matched_by == "citation":
        notes.append("The draft gives no party names next to this number. Compare the case shown.")
    if not evidence.numbers_agree:
        notes.append("The numbers given for this case do not belong together.")
    if evidence.matched_by == "names":
        notes.append(
            "Found by party names and year. The SCC, AIR or other number itself was not checked."
        )
    if evidence.matched_by is None and evidence.covered:
        notes.append(
            "This does not mean that the case is false. Our data has gaps, so look it up elsewhere."
        )
    match evidence.quote:
        case "judgment":
            notes.append(
                "The words are in the judgment. Read the page: they may be an argument or a quote"
                " from another case, not the court's own finding."
            )
        case "headnote":
            notes.append(
                "The words are only in the headnote, which editors wrote. The court did not say them."
            )
        case "unclear":
            notes.append(
                "The words are in the report, but may be from the headnote and not the judgment."
            )
        case "missing":
            notes.append(
                "The quoted words are not in the text that we hold. Any similar passage is shown."
            )
        case "no text":
            notes.append("The quote was not checked: we do not hold the text of this case.")
    return notes
