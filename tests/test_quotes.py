import pytest

from k_ethical.quotes import closest, find

TEXT = (
    "The appeal is allowed. A decree shall not be passed merely because the defend-\n"
    "ant is absent; the court's duty remains. The well-known rule is now here applied to 1,234 cases. "
    "It is settled that delay alone does not defeat the claim of a person who was never told."
)


@pytest.mark.parametrize(
    "quote",
    [
        "A decree shall not be passed merely because the defendant is absent",
        "a DECREE shall  not\nbe passed merely",
        "the court\u2019s duty remains.",
        "The well-known rule is now here applied",
        "A decree shall not be passed ... the court's duty remains",
        "It is settled that delay alone does not defeat the claim [of the appellant]",
        "delay alone does not defeat the claim (emphasis supplied)",
    ],
)
def test_true_quotes(quote):
    match = find(quote, TEXT)
    assert 0 <= match.start < match.end <= len(TEXT)


@pytest.mark.parametrize(
    "quote",
    [
        "A decree shall be passed merely because the defendant is absent",  # "not" removed
        "The well-known rule is nowhere applied",
        "applied to 1,235 cases",
        "delay alone does defeat the claim",
        "the court's duty remains ... A decree shall not be passed",  # wrong order
        "A decree shall ... be passed ... never ... absent",
        "decree",  # too short to mean anything
        "",
    ],
)
def test_false_quotes(quote):
    assert find(quote, TEXT) is None


def test_an_ellipsis_that_hides_a_not():
    assert find("A decree shall ... be passed merely because", TEXT).turns
    assert not find("A decree shall not be passed ... the court's duty remains", TEXT).turns


def test_only_whole_notes_in_round_brackets_are_ignored():
    assert find("delay alone (sic) does not defeat the claim", TEXT)
    assert find("delay alone (the classic mark of guilt) does not defeat the claim", TEXT) is None


@pytest.mark.parametrize("note", ["(sic)", "( Sic. )", "(emphasis supplied)"])
def test_no_word_may_be_missing_beside_a_note(note):
    text = f"The witness said that he {note} never saw the deed."
    match = find("said that he never saw the deed", text)
    assert text[match.start : match.end] == f"said that he {note} never saw the deed"
    assert find(f"said that he {note} never saw the deed", text)
    assert find(f"said that he {note} saw the deed", text) is None
    assert find(f"said that {note} never saw the deed", text) is None
    assert find(f"said that he {note} saw the deed", text.replace(note, "")) is None


def test_begin_skips_the_headnote():
    assert find("The appeal is allowed.", TEXT, begin=10) is None


def test_left_out_words_may_not_be_far_apart():
    text = "The first part is here. " + "Filler words. " * 400 + "The last part is there."
    assert find("The first part ... The last part", text) is None


def test_closest_shows_the_passage_that_was_changed():
    start, end = closest("A decree shall be passed merely because the defendant is absent", TEXT)
    assert "shall not be passed" in TEXT[start:end]
    assert closest("Bananas ripen quickly in warm kitchens during summer", TEXT) is None
