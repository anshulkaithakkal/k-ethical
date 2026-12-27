from itertools import product

import pytest

from k_ethical import citations
from k_ethical.cases import Cases, _without_header
from k_ethical.citations import Evidence, Result, check, decide_result, find_citations, same_party
from k_ethical.store import Store

ROWS = [
    ("RAM LAL versus STATE OF PUNJAB & ANR.", "[2024] 2 S.C.R. 100", "2024INSC11", "2024_2_100_110"),
    ("MEERA DEVI versus UNION OF INDIA", "[2024] 3 S.C.R. 200", "2024INSC22", "2024_3_200_210"),
    ("OLD MILLS LTD. versus WORKMEN", "[1973] SUPP. 1 S.C.R. 1", "1973INSC5", "1973_1_1_9"),
    ("SURESH versus STATE OF KERALA", "[1973] 2 S.C.R. 5", "1973INSC6", "1973_2_5_9"),
    ("SURESH versus STATE OF KERALA", "[1973] 3 S.C.R. 5", "1973INSC7", "1973_3_5_9"),
]  # fmt: skip
PAGES = [
    "Ram Lal v. State of Punjab\nHeadnotes\nA tenant cannot be evicted without a written notice.\n",
    "The tenant was heard. A notice to quit must be served on the tenant in writing.",
]


@pytest.fixture
def cases():
    with Store(":memory:") as store:
        cases = Cases(store)
        cases.add_metadata(
            {
                "title": t,
                "citation": c,
                "nc_display": n,
                "path": p,
                "decision_date": f"01-02-{c[1:5]}",
            }
            for t, c, n, p in [*ROWS, ROWS[0]]
        )
        cases.add_judgment("2024_2_100_110", PAGES, len(PAGES[0]))
        yield cases


@pytest.fixture
def facts(cases, monkeypatch):
    """The evidence gathered for a draft, without the final decision."""
    monkeypatch.setattr(citations, "decide_result", lambda evidence: Result.COULD_NOT_CHECK)
    return lambda text: [f.evidence for f in check(text, cases)]


def test_repeated_rows_count_once(cases):
    assert cases.coverage() == {"cases": 5, "texts": 1}


@pytest.mark.parametrize(
    "written",
    [
        "2024 INSC 11",
        "2024INSC11",
        "[2024] 2 S.C.R. 100",
        "(2024) 2 SCR 100",
        "2024 INSC 11 : [2024] 2 S.C.R. 100",
    ],
)
def test_ways_to_write_a_number(facts, written):
    (found,) = facts(f"Reliance is placed on Ram Lal v. State of Punjab, {written}.")
    assert (found.matched_by, found.names_agree, found.numbers_agree) == ("citation", True, True)


def test_supplement_volumes_are_kept_apart(facts):
    assert facts("Old Mills v. Workmen, [1973] Supp. 1 SCR 1")[0].matched_by == "citation"
    assert facts("Old Mills v. Workmen, [1973] 1 SCR 1")[0].matched_by is None


def test_real_number_with_other_parties(facts):
    for names in (
        "Ram Singh v. State of Punjab",
        "Ram Lal v. State of Haryana",
        "Meera Devi v. Union of India",
    ):
        assert facts(f"See {names}, 2024 INSC 11.")[0].names_agree is False, names


def test_parties_may_be_listed_the_other_way_round(facts):
    assert facts("State of Punjab v. Ram Lal, 2024 INSC 11")[0].names_agree is True


def test_two_numbers_of_different_cases(facts):
    (found,) = facts("Ram Lal v. State of Punjab, 2024 INSC 11 : [2024] 3 SCR 200")
    assert found.numbers_agree is False
    (found,) = facts("Ram Lal v. State of Punjab, 2024 INSC 11 : [2024] 9 SCR 999")
    assert found.numbers_agree is False


def test_unknown_number(facts):
    assert facts("Ram Lal v. State of Punjab, 2024 INSC 999")[0].matched_by is None


def test_reports_without_a_known_number_match_on_names_and_year(facts):
    assert facts("Meera Devi v. Union of India, (2024) 5 SCC 77")[0].matched_by == "names"
    assert facts("Meera Devi v. Union of India, AIR 2024 SC 77")[0].matched_by == "names"
    assert facts("Meera Devi v. Union of India, (2011) 5 SCC 77")[0].matched_by is None
    assert facts("Suresh v. State of Kerala, (1973) 5 SCC 77")[0].matched_by == "several"


@pytest.mark.parametrize(
    "number",
    ["2023:PHHC:012345", "AIR 1995 P&H 12", "2021 SCC OnLine Del 45", "2021 SCC OnLine P&H 45"],
)
def test_high_court_citations_are_not_covered(facts, number):
    assert facts(f"Ram Lal v. State of Punjab, {number}")[0].covered is False


@pytest.mark.parametrize(
    ("quote", "where"),
    [
        ("A notice to quit must be served on the tenant in writing.", "judgment"),
        ("A notice to quit need not be served on the tenant in writing.", "missing"),
        ("A tenant cannot be evicted without a written notice.", "headnote"),
        (None, None),
    ],
)
def test_quotes(facts, quote, where):
    text = "In Ram Lal v. State of Punjab, 2024 INSC 11, the Court held" + (
        f" \u201c{quote}\u201d" if quote else "."
    )
    assert facts(text)[0].quote == where


def test_quote_from_a_case_without_text(facts):
    assert (
        facts('Meera Devi v. Union of India, 2024 INSC 22: "every person must be heard first"')[
            0
        ].quote
        == "no text"
    )


def test_quote_belongs_to_the_case_right_after_it_or_else_the_last_one_before(facts):
    quote = "A notice to quit must be served on the tenant"
    first, second = facts(
        f'Meera Devi v. Union of India, 2024 INSC 22 applies. "{quote}" (Ram Lal v. State of Punjab, 2024 INSC 11).'
    )
    assert (first.quote, second.quote) == (None, "judgment")
    first, second = facts(
        f'In Ram Lal v. State of Punjab, 2024 INSC 11 it was held "{quote}". Meera Devi v. Union of India, 2024 INSC 22 agrees.'
    )
    assert (first.quote, second.quote) == ("judgment", None)


def test_nothing_is_passed_over_in_silence(cases, monkeypatch):
    monkeypatch.setattr(citations, "decide_result", lambda evidence: Result.COULD_NOT_CHECK)
    findings = check(
        'As the law says, "no person shall be condemned unheard". See Imaginary Person v. Nobody.',
        cases,
    )
    assert [f.quote for f in findings] == [None, "no person shall be condemned unheard"]
    assert findings[0].cited == "Imaginary Person v. Nobody"


def test_place_and_page(cases, monkeypatch):
    monkeypatch.setattr(citations, "decide_result", lambda evidence: Result.QUOTE_FOUND)
    (finding,) = check(
        'Ram Lal v. State of Punjab, 2024 INSC 11: "served on the tenant in writing"', cases
    )
    assert finding.place == "S.C.R. page 101"


def test_several_citations_in_one_sentence():
    found = find_citations(
        "See Ram Lal v. State of Punjab, (2019) 4 SCC 12 : AIR 2019 SC 45; Meera Devi v. Union of India, 2024 INSC 22 and 2024 INSC 11"
    )
    assert [(c.left, c.right, len(c.numbers)) for c in found][:1] == [
        ("Ram Lal", "State of Punjab", 2)
    ]
    assert found[1].left == "Meera Devi"


@pytest.mark.parametrize(
    ("text", "left", "right"),
    [
        (
            "held so.\n21 Rayala Corp. v Director of Enforcement, 2024 INSC 1",
            "Rayala Corp.",
            "Director of Enforcement",
        ),
        (
            "as J. in Old Mills Ltd. v. M/s Fraser and Ross 2024 INSC 1",
            "Old Mills Ltd.",
            "M/s Fraser and Ross",
        ),
        (
            "In the case of A.K. Gopalan v. State of A.P. & Ors., 2024 INSC 1",
            "A.K. Gopalan",
            "State of A.P. & Ors.",
        ),
        (
            "The appeal of Mr Rao failed. Ram Lal vs. State, reported in 2024 INSC 1",
            "Ram Lal",
            "State",
        ),
        ("Ram Lal v. State was argued. The number 2024 INSC 1 was given.", "", ""),
    ],
)
def test_reading_names(text, left, right):
    found = next(c for c in find_citations(text) if c.numbers)
    assert (found.left, found.right) == (left, right)


def test_same_party():
    assert same_party("State of AP", "STATE OF A.P. AND ANR.")
    assert same_party("A.K. Gopalan", "A. K. GOPALAN")
    assert same_party("M/s. A.K. Sarkar & Co.", "M/S A.K. SARKAR & CO.")
    assert same_party("Kesavananda Bharati", "HIS HOLINESS KESAVANANDA BHARATHI SRIPADAGALVARU")
    assert same_party("M/s Old Mills Pvt. Ltd.", "OLD MILLS LTD.")
    assert same_party("UOI", "UNION OF INDIA & ORS.")
    assert not same_party("Ram Singh", "RAM LAL")
    assert not same_party("The", "THE STATE")


def test_running_headers_are_removed():
    assert (
        _without_header("[2024] 9 S.C.R.  773\nRam Lal v. State\n9. This is text")
        == "9. This is text"
    )
    assert _without_header("772 [2024] 9 S.C.R.\nDigital Supreme Court Reports\nText") == "Text"
    assert _without_header("First line v. second\nText") == "First line v. second\nText"


# --- rules that decide_result must follow, whatever else it does ---

ALL_EVIDENCE = [
    Evidence(*values)
    for values in product(
        (True, False),
        ("citation", "names", "several", None),
        (True, False, None),
        (True, False),
        ("judgment", "headnote", "unclear", "missing", "no text", None),
    )
]


@pytest.mark.parametrize("e", ALL_EVIDENCE, ids=str)
def test_decision_rules(e):
    result = decide_result(e)
    assert isinstance(result, Result)
    if not e.covered:
        assert result == Result.COULD_NOT_CHECK
    elif e.matched_by is None:
        assert result == Result.NOT_IN_INDEX
    elif e.names_agree is False or not e.numbers_agree or e.quote == "missing":
        assert result == Result.MISMATCH
    if result == Result.QUOTE_FOUND:
        assert e.quote == "judgment"
