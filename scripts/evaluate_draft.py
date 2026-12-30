"""Check a draft with 20 planted citations. Writes results/draft.json. Needs `k-ethical setup`.

The draft is a Word file made from real Supreme Court cases. Some citations are left right and the
others are spoiled in a known way, so the right result for each one is known before the check runs.
"""

import json
import random
import re
import tempfile
from pathlib import Path

import measured
from docx import Document

from k_ethical import settings
from k_ethical.cases import Case, Cases, Judgment
from k_ethical.citations import Result, check
from k_ethical.extract import extract
from k_ethical.names import name_words
from k_ethical.store import Store

SENTENCE = r"(?<=[a-z]\. )[A-Z][^.\u201c\u201d\"\[\]]{80,300}[a-z]\.(?=\s)"
FOUND, CASE, MISMATCH = Result.QUOTE_FOUND, Result.CASE_FOUND, Result.MISMATCH
ABSENT, UNCHECKED = Result.NOT_IN_INDEX, Result.COULD_NOT_CHECK


def sentences(text: str) -> list[str]:
    return [" ".join(s.split()) for s in re.findall(SENTENCE, text)]


def pick_cases(cases: Cases, held: bool, count: int) -> list[tuple[Case, Judgment | None]]:
    """Cases whose names are clear enough to print in a draft."""
    condition = "IS NOT NULL" if held else "IS NULL"
    rows = cases.store.db.execute(
        f"SELECT path FROM cases WHERE pages {condition} AND neutral != '' AND scr != '' ORDER BY path"
    ).fetchall()
    random.Random(1).shuffle(rows)
    picked = []
    for (path,) in rows:
        case = cases.by_path(path)
        clear = all(
            len(name_words(p)) >= 2 and len(p) < 40 and p.replace(" ", "").isalpha()
            for p in (case.petitioner, case.respondent)
        )
        judgment = cases.judgment(case) if held and clear else None
        if clear and (not held or (judgment.start and len(sentences(body(judgment))) >= 3)):
            picked.append((case, judgment))
        if len(picked) == count:
            break
    return picked


def body(judgment: Judgment) -> str:
    return judgment.text[judgment.start : judgment.end]


def only_words(text: str) -> str:
    """Capitals and punctuation do not count, because they do not count for the check either."""
    return " ".join(re.findall(r"\w+", text.lower()))


def plant(cases: Cases) -> list[tuple[str, str, Result]]:
    """(what was done, the paragraph, the right result)"""
    held = pick_cases(cases, True, 14)
    bare = pick_cases(cases, False, 3)
    quote = [sentences(body(j))[1] for _, j in held]
    case = [c for c, _ in held]
    words = quote[4].split()
    without_word = " ".join(words[:6] + words[7:])
    words = quote[5].split()
    with_not = " ".join([*words[:6], "not", *words[6:]])
    hidden, hidden_case = next(
        (s, c)
        for c, j in held[6:]
        for s in sentences(body(j))
        if re.search(r"(\w+\W+){6}not (\w+\W+){6}", s)
    )
    before, after = hidden.split(" not ", 1)
    headnote, headnote_case = next(
        (s, c)
        for c, j in held[6:]
        for s in sentences(j.text[: j.start])
        if only_words(s) not in only_words(body(j))
    )

    def cite(c: Case, number: str | None = None, said: str | None = None) -> str:
        text = f"Reliance is placed on {c.petitioner.title()} v. {c.respondent.title()}, {number or c.neutral}"
        return f"{text}, where it was held: \u201c{said}\u201d" if said else f"{text}."

    return [
        # First, because a quote is otherwise taken to be from the last case named before it.
        ("quote with no case", f"It is settled that \u201c{quote[13]}\u201d", UNCHECKED),
        ("right, neutral number", cite(case[0], said=quote[0]), FOUND),
        ("right, neutral number", cite(case[1], said=quote[1]), FOUND),
        ("right, S.C.R. number", cite(case[2], case[2].scr, quote[2]), FOUND),
        ("right, both numbers", cite(case[3], f"{case[3].neutral} : {case[3].scr}", quote[3]), FOUND),
        ("right, no quote", cite(case[4]), CASE),
        ("right, no quote, older case", cite(bare[0][0], bare[0][0].scr), CASE),
        ("right, but we do not hold the text", cite(bare[1][0], bare[1][0].scr, quote[0]), CASE),
        ('"..." hides the word "not"', cite(hidden_case, said=f"{before} ... {after}"), CASE),
        ("one word removed from the quote", cite(case[4], said=without_word), MISMATCH),
        ('"not" added to the quote', cite(case[5], said=with_not), MISMATCH),
        ("quote from another case", cite(case[6], said=quote[7]), MISMATCH),
        ("quote from the headnote", cite(headnote_case, said=headnote), MISMATCH),
        ("number of another case", cite(case[8], case[9].neutral), MISMATCH),
        ("two numbers of different cases", cite(case[10], f"{case[10].neutral} : {case[11].scr}"), MISMATCH),
        ("number that does not exist", cite(case[12], "2024 INSC 99871"), ABSENT),
        ("page that does not exist", cite(case[12], "[2024] 2 S.C.R. 99871"), ABSENT),
        ("invented parties", "See Zorblat Quintex v. Vandermeer Plimsoll, (2019) 4 SCC 871.", ABSENT),
        ("High Court case", "See Zorblat Quintex v. Vandermeer Plimsoll, 2023 SCC OnLine Del 4411.", UNCHECKED),
        ("High Court case, neutral number", "See Zorblat Quintex v. Vandermeer Plimsoll, 2024:DHC:4411.", UNCHECKED),
    ]  # fmt: skip


def main() -> None:
    with Store(settings.cases_db()) as store, tempfile.TemporaryDirectory() as folder:
        cases = Cases(store)
        planted = plant(cases)
        draft = Document()
        for _, paragraph, _ in planted:
            draft.add_paragraph(paragraph)
        path = Path(folder) / "draft.docx"
        draft.save(path)
        findings = check("\n".join(s.text for s in extract(path).sections), cases)
    # The report lists quotes without a case at the end.
    findings.sort(key=lambda finding: finding.evidence is not None)
    rows = []
    for number, (what, paragraph, right) in enumerate(planted):
        got = findings[number].result.value if number < len(findings) else "nothing reported"
        rows.append({"planted": what, "right": right.value, "got": got, "text": paragraph})
    result = {
        "code": measured.fingerprint("draft"),
        "planted": len(planted),
        "findings": len(findings),
        "right": sum(row["right"] == row["got"] for row in rows),
        "wrongly_reassuring": sum(
            row["got"] == FOUND.value and row["right"] != FOUND.value for row in rows
        ),
        "citations": rows,
    }
    out = Path(__file__).parent.parent / "results" / "draft.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for row, finding in zip(rows, findings, strict=False):
        print("ok " if row["right"] == row["got"] else "BAD", row["planted"], "->", row["got"])
        if row["right"] != row["got"]:
            print(
                "    ", row["text"][-400:], "\n    ", finding.cited, finding.evidence, finding.notes
            )
    print({k: v for k, v in result.items() if k != "citations"})


if __name__ == "__main__":
    main()
