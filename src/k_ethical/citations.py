"""Check the Supreme Court citations and quotes in a draft against the public data.

Code gathers the facts for each citation in an `Evidence`, and `decide_result` turns them into one
of five results. No AI is involved.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal

from k_ethical import quotes
from k_ethical.cases import Case, Cases, Judgment
from k_ethical.draft import Citation, find_citations, find_quotes, tidy
from k_ethical.names import name_words, names_fit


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
    """False if this is, or may be, a High Court or tribunal case. Our data has only the Supreme Court."""

    matched_by: Literal["citation", "names", "several", None]
    """citation: its INSC or S.C.R. number is in our data.
    names: the number cannot be looked up (SCC, AIR), but exactly one case fits the names and year.
    several: more than one case fits.
    None: nothing fits."""

    names_agree: bool | None
    """Whether the draft's party names fit the matched case. None: the draft gives
    no names, or only very common ones such as "Singh v. State"."""

    numbers_agree: bool
    """False if the numbers in the draft cannot all be this case: two cases, or a wrong year."""

    quote: Literal["judgment", "headnote", "unclear", "missing", "no text", None]
    """judgment: the words are in the judgment itself.
    headnote: only in the summary or notes written by the law report's editors.
    unclear: similar words were found, but a person must look: the draft changed words in [brackets],
        or its "..." leaves out a word such as "not", or headnote and judgment cannot be told apart.
    missing: we hold the text and the words are not in it.
    no text: we do not hold the text of this case.
    None: the draft quotes nothing here."""


def decide_result(evidence: Evidence) -> Result:
    """The rule at the heart of the product: which result does a lawyer see for these facts?"""
    if not evidence.covered:
        return Result.COULD_NOT_CHECK
    if evidence.matched_by is None:
        return Result.NOT_IN_INDEX
    # `is False`, because None means the names tell us nothing, not that they disagree.
    if evidence.names_agree is False or not evidence.numbers_agree:
        return Result.MISMATCH
    # A headnote is the editor's words, so quoting it as the court's is an error.
    if evidence.quote in ("missing", "headnote"):
        return Result.MISMATCH
    # With several possible cases, we cannot say the quote is from the one the draft means.
    if evidence.quote == "judgment" and evidence.matched_by != "several":
        return Result.QUOTE_FOUND
    return Result.CASE_FOUND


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


# --- checking ---


def check(text: str, cases: Cases) -> list[Finding]:
    """Check every citation in a draft, in the order in which they appear, then quotes with no case."""
    text = tidy(text)
    citations = find_citations(text)
    quoted = find_quotes(text, citations)
    findings = []
    for index, citation in enumerate(citations):
        cited = " ".join(text[citation.start : citation.end].split())
        for quote in [q.text for q in quoted if q.owner == index] or [None]:
            findings.append(_check_one(cited, citation, quote, cases))
    for quote in quoted:
        if quote.owner is None:
            findings.append(
                Finding(
                    "Quote that was not checked",
                    quote.text,
                    Result.COULD_NOT_CHECK,
                    notes=[quote.problem or ""],
                )
            )
    return findings


def _check_one(cited: str, citation: Citation, quote: str | None, cases: Cases) -> Finding:
    kinds = {kind for kind, _, _ in citation.numbers}
    covered = not kinds or bool(kinds & {"neutral", "scr", "sc"})
    case, matched_by, numbers_agree, notes = _match(citation, cases)
    place = source_text = where = None
    if quote and covered:
        where = "no text"
        judgment = cases.judgment(case) if case else None
        if judgment:
            where, span, found_notes = _find_quote(quote, judgment)
            notes += found_notes
            if span:
                place = f"S.C.R. page {judgment.page_at(span[0])}"
                source_text = " ".join(judgment.text[span[0] : span[1]].split())
    evidence = Evidence(
        covered=covered,
        matched_by=matched_by,
        names_agree=_fit(citation, case) if case else None,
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
        notes=_explain(evidence, "unknown" in kinds) + notes,
    )


def _fit(citation: Citation, case: Case) -> bool | None:
    return names_fit(citation.left, citation.right, case.petitioner, case.respondent)


def _match(citation: Citation, cases: Cases) -> tuple[Case | None, str | None, bool, list[str]]:
    """(case, how it matched, whether the numbers agree, notes)"""
    exact = [(kind, number) for kind, number, _ in citation.numbers if kind in ("neutral", "scr")]
    known = {
        case.id: case
        for kind, number in exact
        for case in (cases.by_neutral(number) if kind == "neutral" else cases.by_scr(number))
    }
    if known:
        fitting = [c for c in known.values() if _fit(citation, c)]
        if not fitting and len(known) > 1 and len(exact) == 1:
            return None, "several", True, [_several(list(known.values()), "this number")]
        case = (fitting or list(known.values()))[0]
        return case, "citation", *_compare_numbers(citation, case)
    if exact or not citation.names or any(k == "high court" for k, _, _ in citation.numbers):
        return None, None, True, []
    words = name_words(citation.left) + name_words(citation.right)
    years = None
    if citation.numbers:
        year = citation.numbers[0][2]  # a report can appear a year or two after the decision
        years = (year - 2, year)
    fitting = [c for c in cases.by_words(words, years) if _fit(citation, c) is not False]
    if len(fitting) == 1 and _fit(citation, fitting[0]):
        return fitting[0], "names", True, []
    if fitting:
        return None, "several", True, [_several(fitting, "these names")]
    return None, None, True, []


def _several(cases: list[Case], what: str) -> str:
    some = "; ".join(f"{c.title}, {c.citation}" for c in cases[:5])
    return f"Cases in our data that fit {what}: {len(cases)}. For example: {some}"


def _compare_numbers(citation: Citation, case: Case) -> tuple[bool, list[str]]:
    """Compare every number in the draft with the case, and say which ones could not be compared."""
    agree, unchecked = True, []
    decided = int(case.decided[:4]) if case.decided[:4].isdigit() else None
    for kind, number, year in citation.numbers:
        actual = {"neutral": case.neutral, "scr": case.scr}.get(kind)
        if actual:
            agree = agree and number == actual
            continue
        unchecked.append(number)
        # A report cannot be older than the decision, and rarely appears many years later.
        if decided and not decided <= year <= decided + 5:
            agree = False
    notes = [f"Not checked, because we have no list of these numbers: {', '.join(unchecked)}."]
    return agree, notes if unchecked else []


def _find_quote(quote: str, judgment: Judgment):
    """(where the quote is, its place in the text, notes)"""
    text, start, end = judgment.text, judgment.start, judgment.end
    # First with the words in [brackets] as they are: judgments use brackets too.
    for wording, exact in ((quotes.keep_brackets(quote), True), (quote, False)):
        if match := quotes.find(wording, text[:end], begin=start or 0):
            notes = []
            if not exact:
                notes.append("The draft changed words in [brackets].")
            if match.turns:
                left_out = " ... ".join(" ".join(gap.split())[:300] for gap in match.left_out)
                notes.append(f'"..." leaves out words that can change the meaning: {left_out}')
            if start is None:
                notes.append("We cannot tell whether this is in the headnote or in the judgment.")
            return ("unclear" if notes else "judgment"), (match.start, match.end), notes
        for begin, stop in ((0, start or 0), (end, len(text))):  # what the editors wrote
            if match := quotes.find(wording, text[:stop], begin=begin):
                return "headnote", (match.start, match.end), []
    return "missing", quotes.closest(quote, text), []


def _explain(evidence: Evidence, court_unknown: bool) -> list[str]:
    if not evidence.covered:
        return [
            "This report also has High Court cases, so we cannot tell which court decided this one."
            " A Supreme Court case shown here only has similar parties."
            if court_unknown
            else "Our data has only Supreme Court cases."
        ]
    notes = []
    if evidence.names_agree is False:
        notes.append("The draft's party names differ from the case shown. Compare the spelling.")
    if evidence.names_agree is None and evidence.matched_by == "citation":
        notes.append(
            "The draft gives no names here, or only very common ones. Compare the case shown."
        )
    if not evidence.numbers_agree:
        notes.append("The numbers given for this case do not belong together.")
    if evidence.matched_by == "names":
        notes.append(
            "Found by party names and year. The number in the draft itself was not checked."
        )
    if evidence.matched_by is None:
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
                "The words are only in the headnote or notes, which editors wrote. The court did not say them."
            )
        case "unclear":
            notes.append("Similar words are in the report. Compare them yourself.")
        case "missing":
            notes.append(
                "The quoted words are not in the text that we hold. Any similar passage is shown."
            )
        case "no text":
            notes.append("The quote was not checked: we do not hold the text of this case.")
    return notes
