import pytest

from k_ethical.context import full_question, leans_on_earlier, named_matter
from k_ethical.llm import ModelError


class Rewrites:
    def __init__(self, reply):
        self.reply = reply

    def complete(self, system, user, schema):
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.mark.parametrize(
    "question", ["and the rent?", "when was it sent?", "why?", "What about June?"]
)
def test_leans_on_earlier(question):
    assert leans_on_earlier(question)


@pytest.mark.parametrize("question", ["What is the monthly rent?", "When did she join the school?"])
def test_stands_on_its_own(question):
    assert not leans_on_earlier(question)


@pytest.mark.parametrize(
    "reply",
    [
        {"question": "When was the notice sent to Mr. Dhanoa?"},  # a name from nowhere
        {"question": "Was the notice sent on 5 April 2025?"},
        {"question": "why?"},
        {"question": None},
        {},
        ModelError("it stopped"),
    ],
)
def test_a_reading_with_anything_new_in_it_is_refused(reply):
    assert full_question("when was it sent?", ["Who signed the notice?"], Rewrites(reply)) is None


def test_a_reading_in_the_user_s_own_words():
    model = Rewrites({"question": "When was the notice sent?"})
    assert full_question("when was it sent?", ["Who signed the notice?"], model)
    assert full_question("when was it sent?", [], model) is None
    assert full_question("when was it sent?", ["Who signed the notice?"], None) is None


def test_named_matter():
    a = (1, "Harbans Textiles v Lakeview Estates (eviction)")
    b = (2, "Harbans Textiles v Sohal Roofing (repairs)")
    assert named_matter("Did Lakeview get the rent?", [a, b]) == a
    assert named_matter("Did Harbans pay?", [a, b]) is None  # in both
    assert named_matter("Lakeview or Sohal?", [a, b]) is None
    assert named_matter("Was there an eviction?", [a, b]) is None  # not the name of a party
