"""The `k-ethical` command."""

import argparse
import os
import signal
import sys
import threading
import webbrowser
from pathlib import Path

from k_ethical import settings

INSTALL_LLAMA = "winget install llama.cpp" if os.name == "nt" else "brew install llama.cpp"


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
    serve = commands.add_parser("serve", help="open the app")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--no-ai", action="store_true", help="plain search only, starts faster")
    serve.add_argument("--no-browser", action="store_true")
    options = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):  # Windows consoles may not use UTF-8
        stream.reconfigure(encoding="utf-8", errors="replace")
    if options.command != "setup":
        os.environ["HF_HUB_OFFLINE"] = "1"  # read when the library is first imported
    try:
        actions = {"setup": _setup, "index": _index, "check": _check, "serve": _serve}
        return actions.get(options.command, _chat)(options)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


def _setup(options: argparse.Namespace) -> int:
    from k_ethical import install, llm

    install.setup(with_ai=not options.no_ai)
    if not options.no_ai and not llm.find_server(settings.home()):
        print(f"\nOne more step for AI answers: run  {INSTALL_LLAMA}")
    print("\nDone. From here on the app needs no internet.")
    return 0


def _index(options: argparse.Namespace) -> int:
    from k_ethical.search import load_embedder
    from k_ethical.store import Store, cloud_service

    if service := cloud_service(options.folder):
        print(
            f"Warning: {service} seems to copy this folder to the cloud. These files leave the office."
        )
    embedders = load_embedder()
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
    if not embedders:
        print("\nSearch by words only: the search model is missing. Run: k-ethical setup")
    return 0


def _check(options: argparse.Namespace) -> int:
    from k_ethical import show
    from k_ethical.cases import Cases
    from k_ethical.citations import check
    from k_ethical.extract import extract
    from k_ethical.store import Store

    if not settings.cases_db().exists():
        raise OSError("the Supreme Court data is missing. Run: k-ethical setup")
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

    embedders, model = _start(options)
    with Store(settings.firm_db()) as store:
        Chat(store, embedders, model).run()
    return 0


def _start(options: argparse.Namespace):
    """The search model and the AI model, or None for each one that is missing."""
    from k_ethical import install, llm
    from k_ethical.search import load_embedder

    # Closing the window must also end the AI model. A normal exit does that; being killed does not.
    for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: sys.exit(0))
    model = None
    if not options.no_ai:
        program = llm.find_server(settings.home())
        file = settings.models_dir() / install.LANGUAGE_MODEL.name
        if not program:
            print(f"AI answers are off: llama.cpp is missing. Run: {INSTALL_LLAMA}")
        elif not file.exists():
            print("AI answers are off: the language model is missing. Run: k-ethical setup")
        else:
            print("Starting the local AI model...")
            try:
                model = llm.start(program, file)
            except llm.ModelError as error:
                print(f"AI answers are off: {error}.")
    embedders = load_embedder()
    if not embedders:
        print("Search by words only: the search model is missing. Run: k-ethical setup")
    return embedders, model


def _serve(options: argparse.Namespace) -> int:
    import uvicorn

    from k_ethical.app import create_app

    embedders, model = _start(options)
    address = f"http://127.0.0.1:{options.port}"
    print(f"k-ethical is running at {address}  (press Ctrl+C to stop)")
    if not options.no_browser:
        threading.Timer(1, webbrowser.open, [address]).start()
    uvicorn.run(
        create_app(embedders, model), host="127.0.0.1", port=options.port, log_level="warning"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
