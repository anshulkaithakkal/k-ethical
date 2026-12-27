import numpy as np
import pytest

from k_ethical.search import search
from k_ethical.store import Store


@pytest.fixture
def store(firm):
    with Store(":memory:") as store:
        store.index_folder(firm, lambda batch: np.array([meaning(t) for t in batch]))
        yield store


def meaning(text):
    """A stand-in for the embedding model: 'landlord' and 'lessor' mean the same."""
    about_landlord = "landlord" in text or "lessor" in text
    return np.array([1.0, 0.0] if about_landlord else [0.0, 1.0])


def matter(store, name):
    return next(i for i, n, _ in store.matters() if n == name)


def test_finds_the_file_and_the_place(store):
    best = search(store, "What is the monthly rent?")[0]
    assert (best.matter, best.document, best.locator) == ("Alpha", "Alpha/lease.txt", "text")


def test_other_matters_never_appear(store):
    beta = [matter(store, "Beta")]
    for query in ("zebra clause", "monthly", "landlord", "rent zebra client loose"):
        found = search(store, query, beta, embed=meaning)
        assert {p.matter for p in found} <= {"Beta"}, query


def test_a_full_result_page_from_one_matter_does_not_hide_another(firm):
    for i in range(80):
        (firm / f"Alpha/{i}.txt").write_text(f"cheque cheque cheque {i}")
    with Store(":memory:") as store:
        store.index_folder(firm)
        assert search(store, "cheque", [matter(store, "Beta")])


def test_no_chosen_matter_means_no_results(store):
    assert search(store, "rent", []) == []


def test_meaning_finds_what_words_miss(store):
    assert search(store, "lessor") == []
    assert search(store, "lessor", embed=meaning)[0].document == "Alpha/old/notes.txt"


def test_quoted_phrase(store):
    assert [p.matter for p in search(store, '"insufficient funds"', embed=meaning)] == ["Beta"]
    assert search(store, '"funds insufficient"', embed=meaning) == []


@pytest.mark.parametrize("query", ["", "???", '"', "AND OR NOT", "text:*", "a' --", "NEAR(", '""'])
def test_odd_queries_do_not_fail(store, query):
    search(store, query)
