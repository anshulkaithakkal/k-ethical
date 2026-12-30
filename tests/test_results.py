"""The published results belong to this code, wrong answers did not go up, and the README tells the same."""

import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import measured

from k_ethical import install

RESULTS = measured.ROOT / "results"
README = (measured.ROOT / "README.md").read_text("utf-8")
AGAIN = "The code that decides this result has changed. Measure again: python scripts/{}"
AGAIN_ANSWERS = AGAIN.format("evaluate.py ryzen-5600g")

# The results in the README. Results of another computer may be older, if they say so.
PUBLISHED = "answers-ryzen-5600g"
OLDER = {"answers-m1": "27 December 2026"}

# These may go down, never up. A change that needs a higher number here is not an improvement.
MOST_WRONG = {"practice": 0, "held_out": 3, "long": 3, "unseen": 7}
MOST_OTHER_PASSAGES = {"practice": 0, "held_out": 0, "long": 2, "unseen": 2}


def read(name: str) -> dict:
    return json.loads((RESULTS / f"{name}.json").read_text("utf-8"))


ANSWERS = read(PUBLISHED)
UNSEEN = read("unseen-ryzen-5600g")


@pytest.mark.parametrize("name", ["practice", "held_out", "long"])
def test_answers_were_measured_with_this_code(name):
    assert ANSWERS[name]["code"] == measured.fingerprint("answers"), AGAIN_ANSWERS


def test_the_new_judgments_were_measured_with_this_code():
    assert UNSEEN["code"] == measured.fingerprint("unseen"), AGAIN.format(
        "evaluate_unseen.py ryzen-5600g"
    )


def test_answers_were_measured_with_the_model_that_setup_installs():
    assert ANSWERS["model"] == UNSEEN["model"] == install.LANGUAGE_MODEL.name


@pytest.mark.parametrize("name", ["citations", "draft"])
def test_citations_were_measured_with_this_code(name):
    assert read(name)["code"] == measured.fingerprint(name), AGAIN.format(measured.SCRIPTS[name])


def test_every_older_result_says_when_it_was_measured():
    now = measured.fingerprint("answers")
    for file in RESULTS.glob("answers-*.json"):
        result = read(file.stem)
        codes = {part.get("code") for part in result.values() if isinstance(part, dict)}
        assert codes == {now} or result["measured"] == OLDER[file.stem]
    for day in OLDER.values():
        assert f"({day})" in README


@pytest.mark.parametrize("name", ["practice", "held_out", "long", "unseen"])
def test_wrong_answers_did_not_go_up(name):
    result = UNSEEN["summary"] if name == "unseen" else ANSWERS[name]
    assert result["wrong_answers"] <= MOST_WRONG[name]
    assert result["only_other_passages"] <= MOST_OTHER_PASSAGES[name]


def test_the_summary_counts_what_was_asked():
    asked = UNSEEN["asked"]
    assert len({one["question"] for one in asked}) == len(asked) == 120
    for there, result, name in (
        (True, "right", "right"),
        (True, "wrong", "only_other_passages"),
        (False, "wrong", "wrong_answers"),
    ):
        counted = [
            one for one in asked if (one["answer_in_the_files"], one["result"]) == (there, result)
        ]
        assert len(counted) == UNSEEN["summary"][name]


def test_no_altered_quote_or_planted_citation_passes():
    assert read("citations")["altered_accepted"] == 0
    assert read("draft")["wrongly_reassuring"] == 0


def test_the_readme_tells_the_measured_numbers():
    def row(start: str, tell) -> str:
        results = (ANSWERS["held_out"], ANSWERS["long"], UNSEEN["summary"])
        return f"{start} | " + " | ".join(tell(result) for result in results) + " |"

    def wrong_of_offered(r: dict) -> str:
        wrong = r["wrong_answers"] + r["only_other_passages"]
        return f"**{wrong} of {wrong + r['right']}**"

    for line in (
        row("still offered a passage**", lambda r: f"**{r['wrong_answers']} of {r['no_answer_in_the_files']}**"),
        row("found the right passage", lambda r: f"{r['right']} of {r['answer_in_the_files']}"),
        row("only other passages", lambda r: f"{r['only_other_passages']} of {r['answer_in_the_files']}"),
        row("it was the wrong one**", wrong_of_offered),
        row("(our goal is 10 seconds)", lambda r: f"{r['median_seconds']} seconds"),
        row("Longest waiting time", lambda r: f"{r['slowest_seconds']:.0f} seconds"),
    ):  # fmt: skip
        assert line in README
    long, new = ANSWERS["long"], UNSEEN["summary"]
    there, right, *wrong = (
        long[key] + new[key]
        for key in ("answer_in_the_files", "right", "wrong_answers", "only_other_passages")
    )
    text = " ".join(README.split())
    assert f"In long files it missed {there - right} of {there} answers." in text
    assert f"In {sum(wrong)} of the {sum(wrong) + right} cases where it offered something" in text
    practice, follow = ANSWERS["practice"], ANSWERS["held_out"]["follow_ups"]
    assert (
        f"not in the table: {practice['wrong_answers']} of {practice['no_answer_in_the_files']} wrongly"
        f" offered, and {practice['right']} of {practice['answer_in_the_files']} found."
    ) in README
    assert (
        f"Of {follow['asked']} new follow-up questions, it found the right passage for {follow['right']}."
        in README
    )
    assert (
        f"{read('answers-m1')['held_out']['median_seconds']} seconds ({OLDER['answers-m1']})"
        in README
    )
    quotes, draft = read("citations"), read("draft")
    assert f"{quotes['cases']:,} reported Supreme Court cases" in README
    assert f"true quotes | {quotes['true_found']:,} of {quotes['true']:,}" in README
    assert f"wrongly accepted | {quotes['altered_accepted']} of {quotes['altered']:,}" in README
    assert f"the right result | {draft['right']} of {draft['planted']}" in README


@pytest.fixture
def copy(tmp_path, monkeypatch):
    for folder in ("src", "scripts", "sample"):
        shutil.copytree(measured.ROOT / folder, tmp_path / folder)
    monkeypatch.setattr(measured, "ROOT", tmp_path)
    return tmp_path


@pytest.mark.parametrize(
    "file",
    [
        "src/k_ethical/answer.py",
        "src/k_ethical/extract.py",  # used only through other modules
        "scripts/questions.py",
        "sample/firm/Harbans Textiles v Lakeview Estates (eviction)/lease deed.pdf",
    ],
)
def test_a_change_that_can_change_answers_is_noticed(copy, file):
    before = measured.fingerprint("answers")
    with (copy / file).open("ab") as changed:
        changed.write(b"\n# changed\n")
    assert measured.fingerprint("answers") != before


def test_other_changes_and_line_endings_do_not_count(copy):
    before = {kind: measured.fingerprint(kind) for kind in measured.SCRIPTS}
    assert before == {kind: measured.fingerprint(kind) for kind in measured.SCRIPTS}
    for file in (copy / "src").rglob("*.py"):
        text = file.read_bytes().replace(b"\r\n", b"\n")
        file.write_bytes(text.replace(b"\n", b"\r\n"))
    with (copy / "src/k_ethical/chat.py").open("a") as changed:
        changed.write("# changed\n")
    for name in (".DS_Store", "~$notice.docx"):  # made by a Mac, and by Word while a file is open
        (copy / "sample/firm" / name).touch()
    assert before == {kind: measured.fingerprint(kind) for kind in measured.SCRIPTS}
