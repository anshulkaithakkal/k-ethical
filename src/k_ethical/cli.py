"""The `k-ethical` command."""

import argparse
import os
import signal
import subprocess
import sys
from pathlib import Path

from k_ethical import settings

GET_LLAMA = settings.GET_IT if os.name == "nt" else "Run: brew install llama.cpp"


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="k-ethical", description="Private search and citation checking for a law firm."
    )
    parser.add_argument("--no-ai", action="store_true", help="plain search only, starts faster")
    commands = parser.add_subparsers(dest="command", title="without a command, the chat opens")
    setup = commands.add_parser(
        "setup", help="download the public data and models (needs internet)"
    )
    setup.add_argument("--no-ai", action="store_true", help="skip the 2.5 GB language model")
    index = commands.add_parser("index", help="read a folder in which each subfolder is a matter")
    index.add_argument("folder", type=Path)
    check = commands.add_parser("check", help="check the citations in a draft")
    check.add_argument("draft", type=Path)
    options = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):  # Windows consoles may not use UTF-8
        stream.reconfigure(encoding="utf-8", errors="replace")
    if options.command != "setup":
        os.environ["HF_HUB_OFFLINE"] = "1"  # read when the library is first imported
    try:
        actions = {"setup": _setup, "index": _index, "check": _check}
        return actions.get(options.command, _chat)(options)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 1


def _setup(options: argparse.Namespace) -> int:
    from k_ethical import install, llm

    install.setup(with_ai=not options.no_ai)
    if not options.no_ai and not llm.find_server(settings.home()):
        print(f"\nOne more step for AI answers. {GET_LLAMA}")
    print("\nDone. From here on the app needs no internet.")
    return 0


def _index(options: argparse.Namespace) -> int:
    from k_ethical.store import Store, cloud_service

    if service := cloud_service(options.folder):
        print(
            f"Warning: {service} seems to copy this folder to the cloud. These files leave the office."
        )
    embedders = _search_model()
    with Store(settings.firm_db()) as store:
        report = store.index_folder(options.folder, embedders[0] if embedders else None)
        matters = store.matters()
    print(f"{report.added} read, {report.unchanged} unchanged, {report.removed} removed")
    for _, name, documents in matters:
        print(f"  {name}: {documents} files")
    if report.problems:
        print("\nNot fully read, so not fully searchable:")
        for document, problem in report.problems:
            print(f"  {document}: {problem}")
    return 0


def _check(options: argparse.Namespace) -> int:
    from k_ethical import show
    from k_ethical.cases import Cases
    from k_ethical.citations import check
    from k_ethical.extract import extract
    from k_ethical.store import Store

    if not settings.cases_db().exists():
        raise OSError(f"the Supreme Court data is missing. {settings.GET_IT}")
    draft = extract(options.draft)
    for problem in draft.problems:
        print(f"Warning: {options.draft.name} {problem}")
    if not draft.sections:
        return 1
    with Store(settings.cases_db()) as store:
        findings = check("\n".join(s.text for s in draft.sections), Cases(store))
    show.findings(findings, print)
    return 0


def _chat(options: argparse.Namespace) -> int:
    import contextlib

    from k_ethical.chat import Chat
    from k_ethical.store import Store

    with contextlib.suppress(ImportError):  # not on Windows, whose console does this itself
        import readline  # noqa: F401  arrow keys and earlier questions; nothing is saved

    _offer_download(with_ai=not options.no_ai)
    embedders, model = _start(options)
    with Store(settings.firm_db()) as store:
        Chat(store, embedders, model).run()
    return 0


def _offer_download(with_ai: bool) -> None:
    """Offer to download what is missing, so that the first start needs no commands."""
    from k_ethical import install
    from k_ethical.chat import yes

    parts = install.missing(with_ai)
    if not parts or install.missing_runtime():  # without the runtime, setup would stop as well
        return
    *others, last = parts
    print(
        f"k-ethical still needs {', '.join(others)}{' and ' if others else ''}{last}."
        f" That is one download of {max(0.1, sum(parts.values())):.1f} GB,\nfrom GitHub, Hugging Face"
        " and Amazon's open data service. It sends nothing about you or your files."
    )
    try:
        agreed = yes("Download it now?", input)
    except EOFError:
        return
    if agreed:
        # In a process of its own, because this one has switched off downloads of models.
        command = [sys.executable, "-m", "k_ethical.cli", "setup", *["--no-ai"] * (not with_ai)]
        environment = {k: v for k, v in os.environ.items() if k != "HF_HUB_OFFLINE"}
        subprocess.run(command, env=environment, check=False)
        print()


def _start(options: argparse.Namespace):
    """The search model and the AI model, or None for each one that is missing."""
    from k_ethical import install, llm

    # Closing the window must also end the AI model. A normal exit does that; being killed does not.
    for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: sys.exit(0))
    model = None
    if not options.no_ai:
        program = llm.find_server(settings.home())
        file = settings.models_dir() / install.LANGUAGE_MODEL.name
        if not program:
            print(f"AI answers are off: llama.cpp is missing. {GET_LLAMA}")
        elif problem := install.missing_runtime():
            print(f"AI answers are off: {problem}")
        elif not file.exists():
            print(f"AI answers are off: the language model is missing. {settings.GET_IT}")
        else:
            print("Starting the local AI model...")
            try:
                model = llm.start(program, file)
            except llm.ModelError as error:
                print(f"AI answers are off: {error}.")
    return _search_model(), model


def _search_model():
    """The search model, or None after saying why search is by words only."""
    from k_ethical import install
    from k_ethical.search import load_embedder

    embedders = load_embedder()
    if not embedders:
        reason = install.missing_runtime() or f"the search model is missing. {settings.GET_IT}"
        print(f"Search by words only: {reason}")
    return embedders


if __name__ == "__main__":
    sys.exit(main())
