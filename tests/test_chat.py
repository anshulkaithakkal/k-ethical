import os
from pathlib import Path

import pytest

from fakes import FakeModel
from k_ethical import chat, settings
from k_ethical.cases import Cases
from k_ethical.chat import Chat, to_path
from k_ethical.llm import ModelError
from k_ethical.show import block, plain
from k_ethical.store import Store, survey


@pytest.fixture(autouse=True)
def nothing_opens_on_the_screen(monkeypatch):
    monkeypatch.setattr(chat, "_open", lambda path: pytest.fail(f"tried to open {path}"))


@pytest.fixture
def talk(tmp_path):
    """Type these lines into the chat. Returns everything it printed and asked."""
    with Store(tmp_path / "firm.db") as store:

        def run(*lines, model=None, opened=None):
            typed, printed = iter(lines), []

            def read(prompt):
                printed.append(prompt)
                try:
                    return next(typed)
                except StopIteration:
                    raise EOFError from None

            files = [] if opened is None else opened  # never opened for real
            Chat(store, None, model, read, printed.append, files.append).run()
            return "\n".join(printed)

        run.store = store
        yield run


PICKS_FIRST, PICKS_NONE = {"relevant": [1]}, {"relevant": []}


def test_the_first_words_say_how_far_to_trust_it(talk):
    assert talk().startswith("This is an early version.")
    assert "legal advice" in talk().splitlines()[1]


def test_nothing_is_read_without_a_yes(talk, firm):
    printed = talk(str(firm), "n")
    assert "2 matters, 4 files" in printed
    assert talk.store.matters() == []
    talk(str(firm), "y")
    assert len(talk.store.matters()) == 3  # with the loose file


def test_enter_opens_the_invented_firm_of_the_windows_download(talk, firm, monkeypatch):
    assert "invented firm" not in talk("", "")
    monkeypatch.setenv("K_ETHICAL_SAMPLE", str(firm))
    printed = talk("", "y")
    assert "press Enter to try an invented firm" in printed
    assert "2 matters, 4 files" in printed
    assert "invented firm" not in talk("/folder", "")  # not once the user has a folder


def test_the_whole_account_is_refused(talk):
    for folder in ("~", Path.home().anchor):
        assert "whole computer account" in talk(folder, "y")
    assert talk.store.root() is None


def test_it_asks_which_matter_and_then_keeps_it(talk, firm):
    model = FakeModel(PICKS_FIRST)
    printed = talk(str(firm), "y", "monthly rent?", "1", "y", "zebra clause?", "y", model=model)
    assert printed.count("Which matter?") == 1
    assert printed.count("Looking in: Alpha") == 2
    assert "[1] lease.txt" in printed
    assert "Rs. 85,000" in printed
    assert "instalments" not in "".join(model.prompts)  # that is in Beta


@pytest.mark.parametrize("choice", ["", "9", "0", "-1", "Alpha", "\u0967"])
def test_without_a_matter_nothing_is_searched(talk, firm, choice):
    model = FakeModel(PICKS_FIRST)
    assert "nothing was searched" in talk(str(firm), "y", "monthly rent?", choice, model=model)
    assert model.prompts == []


def test_no_answer_means_no_answer(talk, firm):
    lines = (str(firm), "y", "monthly rent for parking?", "1")
    printed = talk(*lines, model=FakeModel(PICKS_NONE))
    assert "I give no answer" in printed
    assert "85,000" not in printed


def test_close_passages_only_on_request_and_labelled(talk, firm):
    lines = (str(firm), "y", "monthly rent for parking?", "1", "/close")
    printed = talk(*lines, model=FakeModel(PICKS_NONE))
    assert printed.index("NOT answers") < printed.index("85,000")


@pytest.mark.parametrize("model", [None, FakeModel(ModelError("it stopped"))])
def test_plain_search_is_never_called_an_answer(talk, firm, model):
    printed = talk(str(firm), "y", "monthly rent?", "1", model=model)
    assert printed.index("This is not an answer") < printed.index("85,000")


def test_open_only_opens_a_listed_file(talk, firm):
    opened = []
    lines = (str(firm), "y", "/open 1", "monthly rent?", "1", "y", "/open 1", "/open 7", "/open x")
    talk(*lines, model=FakeModel(PICKS_FIRST), opened=opened)
    assert opened == [(firm / "Alpha/lease.txt").resolve()]


def test_open_does_not_follow_a_link_out_of_the_folder(talk, firm, tmp_path):
    secret, lease = tmp_path / "secret.txt", firm / "Alpha/lease.txt"
    secret.write_text("private", encoding="utf-8")

    class SwapsTheFile(FakeModel):
        def complete(self, *args):
            lease.unlink()
            try:
                lease.symlink_to(secret)
            except OSError:
                pytest.skip("this account cannot create links")
            return super().complete(*args)

    opened = []
    lines = (str(firm), "y", "monthly rent?", "1", "y", "/open 1")
    assert "moved or deleted" in talk(*lines, model=SwapsTheFile(PICKS_FIRST), opened=opened)
    assert opened == []


def test_a_new_folder_forgets_the_old_matter(talk, firm, tmp_path):
    other = tmp_path / "other"
    (other / "Gamma").mkdir(parents=True)
    (other / "Gamma/a.txt").write_text("Monthly fees are due.", encoding="utf-8")
    lines = (
        str(firm),
        "y",
        "/matter",
        "1",
        "/folder",
        str(other),
        "y",
        "Which monthly fees?",
        "/open 1",
    )
    printed = talk(*lines, model=FakeModel(PICKS_FIRST))
    assert "This replaces" in printed
    assert "Looking in: Gamma" in printed


def test_unread_files_are_mentioned_when_there_is_no_answer(talk, firm):
    (firm / "Alpha/photo.jpg").write_bytes(b"x")
    printed = talk(str(firm), "y", "monthly parking?", "1", "/unread", model=FakeModel(PICKS_NONE))
    assert "1 files here could not be fully read" in printed
    assert "Alpha/photo.jpg" in printed


def test_mistakes_do_not_end_the_chat(talk, firm):
    printed = talk(str(firm), "y", "/check nothing.docx", "/check", "/cases x", "/what", "/quit")
    assert "the draft could not be opened" in printed
    assert "That did not work: the Supreme Court data is missing" in printed
    assert "/unread" in printed


@pytest.mark.parametrize(
    "file", [r"C:\cases\my draft.docx", r'"D:\a b\draft.docx"', r"\\server\cases\draft.docx"]
)
def test_a_file_that_is_dragged_in_is_not_a_question(talk, firm, file):
    model = FakeModel(PICKS_FIRST)
    assert "put /check before it" in talk(str(firm), "y", file, "1", model=model)
    assert model.prompts == []


def test_check_and_cases(talk, firm, tmp_path):
    with Store(settings.cases_db()) as store, store.db:
        cases = Cases(store)
        row = {"title": "RAM LAL versus STATE OF PUNJAB", "citation": "[2024] 2 S.C.R. 100"}
        row |= {"nc_display": "2024INSC11", "path": "p", "decision_date": "01-02-2024"}
        cases.add_metadata([row])
        cases.add_judgment("p", ["Headnotes\n", "A notice to quit must be in writing."], 10)
    draft = tmp_path / "my draft.txt"
    draft.write_text("See Ram Lal v. State of Punjab, 2024 INSC 11.", encoding="utf-8")
    lines = (str(firm), "y", f'/check "{draft}"', "/cases notice to quit", "/open 1")
    opened, model = [], FakeModel(PICKS_FIRST)
    printed = talk(*lines, model=model, opened=opened)
    assert model.prompts == []
    assert printed.index("This is not an answer") < printed.index("must be in writing")
    assert "[Case found, quote not checked] Ram Lal" in printed
    assert opened == []


def test_hidden_codes_in_a_file_never_reach_the_terminal():
    text = "pay\x1b[2J\x1b]0;x\x07able \u202eton\u202c now\x9b1m\r\nnext"
    assert not set(plain(text) + block(text)) & set("\x1b\x07\x9b\r\u202e\u202c")
    assert (
        plain("\u0915\u094d\u200d\u0937") == "\u0915\u094d\u200d\u0937"
    )  # Hindi joins letters with these


def test_paths_as_people_write_them(tmp_path):
    folder = tmp_path / "my cases (new)"
    folder.mkdir()
    assert to_path(f" '{folder}' ") == folder
    assert to_path(f'"{folder}"') == folder
    if os.name != "nt":  # how a Mac terminal writes a folder that is dragged in
        dragged = str(folder).replace(" ", "\\ ").replace("(", "\\(").replace(")", "\\)")
        assert to_path(dragged) == folder


def test_survey_opens_nothing(firm, monkeypatch):
    monkeypatch.setattr(Path, "read_bytes", lambda _: pytest.fail("a file was opened"))
    assert survey(firm) == (2, 4)


def test_a_follow_up_is_searched_only_after_a_yes(talk, firm):
    model = FakeModel(PICKS_FIRST, full="What is the zebra clause in the lease?")
    start = (str(firm), "y", "What does the lease say on rent?", "1", "y", "and the zebra clause?")
    printed = talk(*start, "n", model=model)
    assert 'Do you mean: "What is the zebra clause in the lease?"' in printed
    assert "type the whole question" in printed
    assert len(model.prompts) == 1
    talk("/matter", "1", start[2], "y", start[5], "y", "y", model=model)
    assert "[Question] What is the zebra clause in the lease?" in model.prompts[-1]


def test_a_follow_up_that_is_not_understood_is_not_guessed(talk, firm):
    model = FakeModel(PICKS_FIRST, full="When did Mr. Dhanoa pay the rent?")  # a name nobody typed
    printed = talk(str(firm), "y", "What is the monthly rent?", "1", "y", "and when?", model=model)
    assert "Do you mean" not in printed
    assert "type the whole question" in printed
    assert len(model.prompts) == 1


@pytest.mark.parametrize("question", ["why?", "rent", "what about it?"])
def test_a_vague_question_is_asked_back(talk, firm, question):
    model = FakeModel(PICKS_FIRST)
    assert "Please ask a full question" in talk(str(firm), "y", question, "1", model=model)
    assert model.prompts == []


def test_a_matter_named_in_the_question_is_confirmed(talk, firm):
    model = FakeModel(PICKS_FIRST)
    lines = (
        str(firm),
        "y",
        "What is the monthly rent in Alpha?",
        "y",
        "y",
        "Is Beta paid monthly?",
        "n",
        "y",
    )
    printed = talk(*lines, model=model)
    assert "Look in Alpha? (y/n)" in printed
    assert "Look in Beta? (y/n)" in printed
    assert printed.count("Looking in: Alpha") == 2
    assert "Looking in: Beta" not in printed


def test_earlier_questions_stay_in_their_matter(talk, firm):
    model = FakeModel(PICKS_FIRST, full="What is the monthly rent?")
    lines = (str(firm), "y", "What is the monthly rent?", "1", "y", "/matter", "2", "and the rent?")
    assert "Do you mean" not in talk(*lines, model=model)


def test_a_find_is_shown_with_its_words_and_confirmed(talk, firm):
    check = {"words": "rent is rs 85,000", "answers": True}
    model = FakeModel(PICKS_FIRST, check, full="What is the monthly rent and the zebra clause?")
    lines = (str(firm), "y", "What is the monthly rent?", "1", "n", "and the zebra clause?")
    printed = talk(*lines, model=model)
    assert '[1] "rent is Rs. 85,000"' in printed  # as the file writes it, not as the model does
    assert printed.index("not certain") < printed.index("Does this answer your question?")
    assert "Then I have no answer" in printed
    assert "Do you mean" not in printed  # a question without an answer explains nothing later
