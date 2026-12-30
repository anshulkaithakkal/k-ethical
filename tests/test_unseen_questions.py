"""The unseen questions are new, and they are fair: each answer is there, and each missing fact is not."""

import os
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import evaluate_unseen
import long_files
import questions
from unseen_questions import ANSWERABLE, MATTERS, UNANSWERABLE

from k_ethical.answer import Answer
from k_ethical.cases import Cases
from k_ethical.extract import Section, split
from k_ethical.store import Passage, Store

# Read before the tests get a data folder of their own. Only `k-ethical setup` downloads the judgments.
HOME = Path(os.environ.get("K_ETHICAL_HOME") or Path.home() / ".k-ethical")


def test_there_are_enough_and_none_is_asked_twice():
    assert len(ANSWERABLE) >= 40 and len(UNANSWERABLE) >= 40
    asked = [question for _, question, *_ in ANSWERABLE + UNANSWERABLE]
    assert [q for q, times in Counter(asked).items() if times > 1] == []


def test_no_judgment_or_question_was_used_before():
    new = [name for names in MATTERS.values() for name in names]
    assert len(set(new)) == len(new) == 15
    assert not set(new) & {name for names in long_files.MATTERS.values() for name in names}
    old = [
        row[1]
        for part in (questions.ANSWERABLE, questions.UNANSWERABLE)
        for s in part.values()
        for row in s
    ]
    assert not {q.lower() for q in old} & {row[1].lower() for row in ANSWERABLE + UNANSWERABLE}


def test_each_question_is_about_a_judgment_in_its_matter():
    for matter, _, file, _ in ANSWERABLE + UNANSWERABLE:
        assert file.removesuffix(".txt") in MATTERS[matter]


@pytest.fixture(scope="module")
def judgments() -> dict[str, str]:
    if not (HOME / "cases.db").exists():
        pytest.skip("needs the judgments that `k-ethical setup` downloads")
    with Store(HOME / "cases.db") as store:
        cases = Cases(store)
        found = {name: cases.by_path(name) for names in MATTERS.values() for name in names}
        texts = {name: cases.judgment(case) if case else None for name, case in found.items()}
    return {f"{name}.txt": judgment.text for name, judgment in texts.items() if judgment}


def test_each_answer_stands_in_a_passage_of_the_named_judgment(judgments):
    passages = {
        file: [" ".join(p.text.split()) for p in split(Section("text", text))]
        for file, text in judgments.items()
    }
    lost = [q for _, q, file, words in ANSWERABLE if not any(words in p for p in passages[file])]
    assert lost == []


def test_no_missing_fact_stands_in_the_named_judgment(judgments):
    texts = {file: " ".join(text.split()) for file, text in judgments.items()}
    there = [q for _, q, file, fact in UNANSWERABLE if re.search(fact, texts[file], re.I)]
    assert there == []


def test_a_dead_model_stops_the_measurement():
    """Its plain search results must not count as answers, least of all in a test that runs only once."""
    passage = Passage(1, "m", "m/a.txt", "page 1", "Rs. 5")
    with pytest.raises(SystemExit, match="did not answer"):
        evaluate_unseen.one(lambda m, q: Answer([passage], note="It broke."), "m", "?", "a", "Rs.")
    given = evaluate_unseen.one(
        lambda m, q: Answer([passage], words=["Rs. 5"], used_ai=True), "m", "?", "a.txt", "Rs. 5"
    )
    assert given["result"] == "right"
