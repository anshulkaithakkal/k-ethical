"""The chat in the terminal. One person, one folder, one matter at a time.

It never guesses. Without a passage that answers the question it says so. If the question is not
clear it asks back, and it never looks in all matters at once. What it does find, the user confirms.
"""

import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from k_ethical import context, settings, show
from k_ethical.answer import Answer, ask
from k_ethical.cases import Cases
from k_ethical.citations import check
from k_ethical.extract import extract
from k_ethical.llm import Model
from k_ethical.search import QueryEmbedder, search
from k_ethical.show import plain
from k_ethical.store import Embedder, Passage, Store, cloud_service, survey

NOTICE = """This is an early version. It was tested on invented files and public judgments, not on real client files.
Check every answer in the file itself. Nothing here is legal advice.
"""
HELP = """Type a question about your files, or one of these:
  /matter          choose another matter
  /cases WORDS     search Supreme Court judgments from 2024 onwards
  /check FILE      check the citations and quotes in a draft
  /open NUMBER     open the file of a passage
  /close           show close passages. They are not answers
  /unread          list what could not be read
  /folder          choose another folder
  /help            show this list
  /quit            stop"""
LONGEST_QUESTION = 2000
_FILE = re.compile(
    r"""["']?([a-z]:[\\/]|\\\\)""", re.I
)  # how Windows writes a file that is dragged in
CASES_SHOWN = 5


class Chat:
    def __init__(
        self,
        store: Store,
        embedders: tuple[Embedder, QueryEmbedder] | None = None,
        model: Model | None = None,
        read: Callable[[str], str] = input,
        write: Callable[[str], None] = print,
        open_file: Callable[[Path], None] | None = None,
    ) -> None:
        self.store, self.model, self.read, self.write = store, model, read, write
        self.embed_passages, self.embed_query = embedders or (None, None)
        self.open_file = open_file or _open
        self.matter: tuple[int, str] | None = None
        self.shown: list[Passage] = []  # what /open can open: only the firm's own files
        self.near: list[Passage] = []
        self.earlier: list[str] = []  # questions in this matter, kept only while the chat is open

    def run(self) -> None:
        """Talk until the user stops with /quit, Ctrl+C or Ctrl+D."""
        try:
            self._start()
            while True:
                line = self.read(f"\n{plain(self.matter[1]) if self.matter else ''}> ").strip()
                if line in ("/quit", "/exit"):
                    return
                try:
                    self._handle(line)
                except (OSError, ValueError) as error:
                    self.write(f"That did not work: {plain(str(error))}")
        except (EOFError, KeyboardInterrupt):
            self.write("")

    def _handle(self, line: str) -> None:
        command, _, rest = line.partition(" ")
        rest = rest.strip()
        if not line:
            return
        if not line.startswith("/"):
            self._question(line)
        elif command == "/matter":
            self._choose_matter()
        elif command == "/cases":
            self._cases(rest)
        elif command == "/check":
            self._check(rest)
        elif command == "/open":
            self._open(rest)
        elif command == "/close":
            self._close()
        elif command == "/unread":
            self._unread()
        elif command == "/folder":
            self._choose_folder()
        else:
            self.write(HELP)

    # --- the folder ---

    def _start(self) -> None:
        self.write(NOTICE)
        root = self.store.root()
        if root and root.is_dir():
            self.write(f"Folder: {plain(str(root))}. Looking for changes...")
            self._index(root)
        else:
            if root:
                self.write(f"The folder {plain(str(root))} is not there any more.")
            self._choose_folder()
        self.write("\nAsk a question, or type /help.")

    def _choose_folder(self) -> None:
        """Nothing is read before the user has seen what it is and agreed."""
        sample = None if self.store.root() else settings.sample()
        question = "Which folder may I read? Each subfolder is one matter. Drag it into this window"
        question += (
            ", or press Enter to try an invented firm.\n> " if sample else ", or type it.\n> "
        )
        while True:
            answer = self.read(question)
            if not answer.strip():
                if self.store.root():
                    return
                if not sample:
                    continue
                answer = str(sample)
            folder = to_path(answer).resolve()
            if not folder.is_dir():
                self.write("There is no such folder.")
                continue
            home = Path.home().resolve()
            if folder == home or folder in home.parents:
                self.write("That is your whole computer account. Choose only the case files.")
                continue
            matters, files = survey(folder)
            self.write(f"{plain(str(folder))}: {matters} matters, {files} files.")
            if service := cloud_service(folder):
                self.write(f"Warning: {service} seems to copy this folder to the cloud.")
            old = self.store.root()
            if old and old != folder:
                self.write(f"This replaces {plain(str(old))}. Your own files are not changed.")
            if self._yes("Read them?"):
                self._index(folder)
                return

    def _index(self, folder: Path) -> None:
        report = self.store.index_folder(folder, self.embed_passages)
        self.shown, self.near = [], []
        if self.matter and self.matter not in self._matters():
            self._use(None)
        self.write(f"{report.added} read, {report.unchanged} unchanged, {report.removed} removed.")
        if report.problems:
            self.write(f"{len(report.problems)} could not be fully read. Type /unread to see why.")

    def _unread(self) -> None:
        problems = self.store.problems()
        for document, problem in problems:
            self.write(f"  {plain(document)}: {plain(problem)}")
        if not problems:
            self.write("Everything in the folder was read.")

    # --- the matter ---

    def _matters(self) -> list[tuple[int, str]]:
        return [(number, name) for number, name, _ in self.store.matters()]

    def _choose_matter(self) -> bool:
        matters = self._matters()
        if not matters:
            self.write("There are no files to search. Type /folder to choose a folder.")
            return False
        if len(matters) == 1:
            self._use(matters[0])
            self.write(f"There is one matter: {plain(self.matter[1])}")
            return True
        self.write("Which matter?")
        for number, (_, name) in enumerate(matters, start=1):
            self.write(f"  {number}. {plain(name)}")
        choice = self.read("Number: ").strip()
        if not re.fullmatch(r"[0-9]{1,6}", choice) or not 1 <= int(choice) <= len(matters):
            self.write("No matter chosen, so nothing was searched.")
            return False
        self._use(matters[int(choice) - 1])
        return True

    def _use(self, matter: tuple[int, str] | None) -> None:
        if matter != self.matter:
            self.earlier, self.shown, self.near = [], [], []
        self.matter = matter

    def _settle_matter(self, question: str) -> bool:
        """Make sure that one matter is chosen. If the question names another one, ask."""
        named = context.named_matter(question, self._matters())
        if named and named != self.matter and self._yes(f"Look in {plain(named[1])}?"):
            self._use(named)
        return self.matter is not None or self._choose_matter()

    # --- questions ---

    def _question(self, question: str) -> None:
        if len(question) > LONGEST_QUESTION:
            self.write("That is too long for a question. To check a draft, use /check FILE.")
            return
        if _FILE.match(question):
            self.write(
                "That is a file, not a question. To check it as a draft, put /check before it."
            )
            return
        if not self._settle_matter(question):
            return
        question = self._clear(question)
        if question is None:
            return
        self.earlier.append(question)
        number, name = self.matter
        self.write(f"Looking in: {plain(name)}")
        answer = ask(self.store, question, [number], self.embed_query, self.model)
        self.shown = self._answer(answer)
        if (
            answer.used_ai
            and answer.passages
            and not self._yes("\nDoes this answer your question?")
        ):
            self.earlier.pop()
            self.write("Then I have no answer. Try other words, or /close for close passages.")
        if not answer.used_ai or not answer.passages:
            unread = sum(path.startswith(f"{name}/") for path, _ in self.store.problems())
            if unread:
                self.write(f"{unread} files here could not be fully read. Type /unread.")

    def _clear(self, question: str) -> str | None:
        """The question in a form that can be searched, or None after asking for a better one."""
        if self.earlier and context.leans_on_earlier(question):
            full = context.full_question(question, self.earlier, self.model)
            if full and context.subject(full) == context.subject(question):
                return question
            if full and self._yes(f'Do you mean: "{plain(full)}"?'):
                return full
            self.write("Then please type the whole question, so that I do not guess.")
            return None
        if context.too_vague(question):
            about = " ".join(context.subject(question))
            self.write(
                f'What do you want to know about "{plain(about)}"? Please ask a full question.'
                if about
                else "What is this about? Please ask a full question."
            )
            return None
        return question

    def _cases(self, words: str) -> None:
        """Plain search. The AI does not pick here: it offered a wrong passage when we tried it."""
        if not words:
            self.write("Write the words after it: /cases notice before eviction")
            return
        with Store(_cases_db()) as store:
            cases = Cases(store)
            found = search(store, words[:LONGEST_QUESTION], None, CASES_SHOWN)
            titles = {p.document: cases.by_path(p.document) for p in found}

        def describe(passage: Passage) -> str:
            case = titles[passage.document]
            title = f"{case.title}, {case.citation}" if case else passage.document
            return f"{title}, {passage.locator}"

        self.shown, self.near = [], []
        self.write("Looking in: Supreme Court judgments from 2024 onwards")
        if not found:
            self.write("Nothing here matches. Try other words.")
            return
        self.write("This is not an answer, only passages with similar words:")
        self._passages(found, describe)

    def _answer(self, answer: Answer) -> list[Passage]:
        """Print an answer, and return the passages that were printed."""
        self.near = answer.others
        if answer.used_ai and answer.passages:
            # Our tests show that the AI is sometimes wrong here, so nothing is called an answer.
            self.write("I am not certain. These words in your files may answer it:")
            for number, words in enumerate(answer.words, start=1):
                self.write(f'  [{number}] "{plain(words)}"')
            self._passages(answer.passages, _place)
            return answer.passages
        if answer.used_ai:
            self.write("I found no passage that answers this, so I give no answer.")
            self.write("Try other words, /matter for another matter, or /close for close passages.")
            return []
        if answer.passages:
            self.write(f"{answer.note}\nThis is not an answer, only passages with similar words:")
            self._passages(answer.passages, _place)
            return answer.passages
        self.write("Nothing here matches, so I give no answer. Try other words.")
        return []

    def _close(self) -> None:
        if not self.near:
            self.write("There are no other passages for the last question.")
            return
        self.write("These are NOT answers. They are only the closest passages:")
        self._passages(self.near, _place)
        self.shown = self.near

    def _passages(self, passages: list[Passage], describe: Callable[[Passage], str]) -> None:
        for number, passage in enumerate(passages, start=1):
            self.write(f"\n[{number}] {plain(describe(passage))}\n{show.block(passage.text)}")

    def _open(self, number: str) -> None:
        if not re.fullmatch(r"[0-9]{1,6}", number) or not 1 <= int(number) <= len(self.shown):
            self.write("Give the number of a passage from your files, such as /open 1")
            return
        root = self.store.root()
        path = (root / self.shown[int(number) - 1].document).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            self.write("This file has been moved or deleted.")
            return
        self.open_file(path)

    # --- drafts ---

    def _check(self, file: str) -> None:
        if not file:
            self.write("Write the file after it, or drag it into this window: /check draft.docx")
            return
        draft = extract(to_path(file))
        for problem in draft.problems:
            self.write(f"Warning: the draft {plain(problem)}")
        if draft.sections:
            with Store(_cases_db()) as store:
                show.findings(
                    check("\n".join(s.text for s in draft.sections), Cases(store)), self.write
                )

    def _yes(self, question: str) -> bool:
        return yes(question, self.read)


def yes(question: str, read: Callable[[str], str]) -> bool:
    while True:
        answer = read(f"{question} (y/n) ").strip().lower()
        if answer in ("y", "yes", "n", "no"):
            return answer[0] == "y"


def to_path(text: str) -> Path:
    """A path as people type it, or as a terminal writes it when a file is dragged in."""
    text = text.strip()
    if len(text) > 1 and text[0] == text[-1] and text[0] in "'\"":
        text = text[1:-1]
    elif os.name != "nt" and not Path(text).expanduser().exists():
        text = re.sub(r"\\(.)", r"\1", text)
    return Path(text).expanduser()


def _place(passage: Passage) -> str:
    return f"{passage.document.removeprefix(f'{passage.matter}/')}, {passage.locator}"


def _cases_db() -> Path:
    if not settings.cases_db().exists():
        raise OSError(f"the Supreme Court data is missing. {settings.GET_IT}")
    return settings.cases_db()


def _open(path: Path) -> None:
    if os.name == "nt":
        os.startfile(path)
    else:
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", str(path)], check=False)
