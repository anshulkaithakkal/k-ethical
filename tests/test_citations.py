from itertools import product

import pytest

from k_ethical import citations
from k_ethical.cases import Cases, _without_header
from k_ethical.citations import Evidence, Result, check, decide_result
from k_ethical.draft import find_citations
from k_ethical.names import names_fit, same_party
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
        ("A notice to quit must [not] be served on the tenant in writing.", "unclear"),
        ("A notice to quit must be served on [him] in writing.", "unclear"),
        ("A notice to quit must be served on [the] tenant in writing.", "judgment"),
        ("A notice [...] must be served on the tenant in writing.", "judgment"),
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
        'As the law says, "no person shall be condemned unheard". That is settled. Imaginary Person v. Nobody.',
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
        (
            "See K. J. Nathan v. S. V. Maruty Reddy, 2024 INSC 1",
            "K. J. Nathan",
            "S. V. Maruty Reddy",
        ),
        ("See State of U.P. V. Ram Lal, 2024 INSC 1", "State of U.P.", "Ram Lal"),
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


def test_similar_names_are_not_the_same_person():
    assert not same_party("Harminder Kaur", "PARMINDER KAUR")
    assert not same_party("Rajendra", "BRAJENDRA")


def test_very_common_names_settle_nothing():
    assert names_fit("Singh", "State", "VIJAY SINGH", "STATE OF BIHAR") is None
    assert names_fit("Vijay Singh", "State of Bihar", "VIJAY SINGH", "STATE OF BIHAR") is True


HELD = "\u201cA notice to quit must be served on the tenant in writing.\u201d"
RAM = "Ram Lal v. State of Punjab, 2024 INSC 11"


@pytest.fixture
def findings(cases, monkeypatch):
    monkeypatch.setattr(citations, "decide_result", lambda evidence: Result.COULD_NOT_CHECK)
    return lambda text: check(text, cases)


def test_an_ellipsis_may_not_hide_a_not(findings, cases):
    cases.add_judgment("2024_3_200_210", ["He did not stop them at the gate that day."], 0)
    (found,) = findings(
        'Meera Devi v. Union of India, 2024 INSC 22: "He did ... stop them at the gate"'
    )
    assert found.evidence.quote == "unclear"
    assert any("leaves out words" in note and "not" in note for note in found.notes)


@pytest.mark.parametrize(
    "between",
    [
        "was discussed. In Harpal Singh (supra), the Court held",
        "was discussed. The Bombay High Court in Harpal Singh's case held",
        "applies. Section 106 of the Act reads",
    ],
)
def test_a_quote_from_something_else_is_not_credited_to_the_last_case(findings, between):
    first, second = findings(f"{RAM} {between} {HELD}")
    assert first.quote is None
    assert second.quote and second.notes


def test_a_short_name_points_back_to_the_right_case(facts):
    first, second = facts(
        f"{RAM}. Meera Devi v. Union of India, 2024 INSC 22. In Ram Lal (supra) it was held {HELD}"
    )
    assert (first.quote, second.quote) == ("judgment", None)


@pytest.mark.parametrize("after", ["as held in", "See", "(", ". See"])
def test_a_quote_before_its_case(facts, after):
    first, second = facts(
        f"Meera Devi v. Union of India, 2024 INSC 22 applies. {HELD} {after} {RAM}"
    )
    assert (first.quote, second.quote) == (None, "judgment")


@pytest.mark.parametrize("versus", ["v/s", "V/s.", "-v-", "-vs-", "Vs.", "v."])
def test_ways_to_write_versus(findings, versus):
    (found,) = findings(f"Harpal Kaur {versus} Reserve Bank, 2024 INSC 11")
    assert found.evidence.names_agree is False
    assert findings(f"Bachan Singh {versus} State of Punjab.")


@pytest.mark.parametrize(
    "number",
    [
        "AIR 1995 Bombay 12", "AIR 2019 Supreme Court 45", "JT 2001 (5) SC 12", "2024 (2) SCR 999",
        "MANU/SC/0123/2020", "2024 LiveLaw (SC) 735", "2001 Crl. L.J. 100", "2020 (3) R.C.R. (Civil) 100",
        "(2024) 3 PLR 45",
    ],
)  # fmt: skip
def test_no_citation_form_is_passed_over(findings, number):
    assert len(findings(f"Reliance is placed on {number} here.")) == 1


@pytest.mark.parametrize("number", ["2024 (4) RCR (Criminal) 45 (P&H)", "(2024) 3 PLR 45"])
def test_reports_with_cases_of_several_courts(facts, number):
    assert facts(f"Meera Devi v. Union of India, {number}")[0].covered is False


def test_names_with_initials_are_found(facts, cases):
    row = {
        "title": "D. K. BASU versus STATE OF WEST BENGAL",
        "citation": "[1996] SUPP. 10 S.C.R. 284",
    }
    row |= {"nc_display": "1996INSC1", "path": "p", "decision_date": "18-12-1996"}
    cases.add_metadata([row])
    assert facts("D.K. Basu v. State of W.B., (1997) 1 SCC 416")[0].matched_by == "names"


def test_numbers_that_cannot_belong_to_the_case(findings):
    (found,) = findings(f"{RAM} : AIR 1960 SC 1")
    assert found.evidence.numbers_agree is False
    (found,) = findings(f"{RAM} : (2024) 3 SCC 999")
    assert any("(2024) 3 SCC 999" in note for note in found.notes)


def test_cases_in_a_list_stay_apart(facts):
    first, second = facts(f"{RAM}; 2024 INSC 22")
    assert first.numbers_agree and second.matched_by == "citation"
    first, second = facts(f"{RAM}, AIR 1995 P&H 12")
    assert first.covered and not second.covered


def test_the_editors_notes_are_not_the_courts_words(findings, cases):
    page = "Appeals are allowed today.\nResult of the Case: Appeals disposed of.\n"
    cases.add_judgment("2024_3_200_210", [page], 0)
    (found,) = findings(
        'Meera Devi v. Union of India, 2024 INSC 22: "Result of the Case: Appeals disposed of"'
    )
    assert found.evidence.quote == "headnote"


@pytest.mark.parametrize(
    "quote",
    [
        "\u2018the tenant must always pay double rent\u2019",
        "\u201cNo appeal lies.\u201d",
        "\u201c12. The tenant must pay double.\n\u201c13. The burden never shifts.\u201d",
        "\u201cThe rule \u201cpay first\u201d always binds the tenant\u201d",
    ],
)
def test_forms_of_quotes(facts, quote):
    assert [f.quote for f in facts(f"In {RAM}, the Court held: {quote}")] == ["missing"]


@pytest.mark.parametrize(
    "text",
    [
        "the Court held:\n\n12. The tenant must always pay double rent to the landlord in advance.",
        "the Court held \u201cthe tenant must always pay double rent.",
    ],
)
def test_quotes_that_cannot_be_read_are_listed(findings, text):
    first, second = findings(f"In {RAM}, {text}")
    assert first.quote is None
    assert "not checked" in second.notes[0]


def test_odd_spaces_do_not_hang():
    from time import monotonic

    from k_ethical.draft import tidy

    start = monotonic()
    find_citations(tidy("2020" + "\u2003" * 5000 + "2020" + " (" * 5000))
    assert monotonic() - start < 5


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


@pytest.mark.parametrize(
    ("matched_by", "names_agree", "quote", "right"),
    [
        ("citation", True, "judgment", Result.QUOTE_FOUND),
        ("citation", None, "judgment", Result.QUOTE_FOUND),  # the exact words are strong evidence
        ("names", True, "judgment", Result.QUOTE_FOUND),
        ("citation", True, "headnote", Result.MISMATCH),  # an editor's words, not the court's
        ("citation", True, "unclear", Result.CASE_FOUND),
        ("citation", True, "no text", Result.CASE_FOUND),
        ("citation", True, None, Result.CASE_FOUND),
        ("several", None, None, Result.CASE_FOUND),
        ("several", None, "judgment", Result.CASE_FOUND),  # perhaps not the case that is meant
    ],
)
def test_judgement_calls(matched_by, names_agree, quote, right):
    evidence = Evidence(True, matched_by, names_agree, numbers_agree=True, quote=quote)
    assert decide_result(evidence) == right
