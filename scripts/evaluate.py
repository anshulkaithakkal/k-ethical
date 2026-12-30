"""Measure the answers. Writes results/answers-NAME.json, where NAME says which computer this is.

The number that matters is wrong answers: a passage offered for a question that the files do not
answer. Each question is asked inside its own matter, as in the chat. Without a graphics card, all sets
together take about half an hour. Leave the computer alone meanwhile, because the waiting times count too.

Needs `k-ethical setup`. Usage: python scripts/evaluate.py NAME [practice] [held_out] [long]
"""

import argparse
import json
import platform
import tempfile
import time
from pathlib import Path

import long_files
import measured
from questions import ANSWERABLE, FOLLOW_UPS, UNANSWERABLE

from k_ethical import install, llm, settings
from k_ethical.answer import ask
from k_ethical.context import full_question, leans_on_earlier
from k_ethical.search import load_embedder
from k_ethical.store import Passage, Store

ROOT = Path(__file__).parent.parent


def right(passage: Passage, file: str, words: str) -> bool:
    return passage.document.endswith(file) and words in " ".join(passage.text.split())


def measure(name: str, put, model) -> dict:
    """`put` asks one question in one matter."""
    seconds, wrong, missed, others = [], [], [], 0
    for matter, question in UNANSWERABLE[name]:
        began = time.monotonic()
        answer = put(matter, question)
        seconds.append(time.monotonic() - began)
        if answer.passages:
            places = [f"{p.document}, {p.locator}" for p in answer.passages]
            wrong.append({"question": question, "offered": places})
    for matter, question, file, words in ANSWERABLE[name]:
        began = time.monotonic()
        answer = put(matter, question)
        seconds.append(time.monotonic() - began)
        marks = [right(p, file, words) for p in answer.passages]
        others += bool(marks) and not any(marks)
        if not any(marks):
            missed.append(question)
    follow = {"asked": 0, "right": 0, "asked_back": 0, "no_answer": 0, "other_passage": []}
    for matter, first, question, file, words in FOLLOW_UPS.get(name, []):
        follow["asked"] += 1
        full = full_question(question, [first], model) if leans_on_earlier(question) else question
        if full is None:
            follow["asked_back"] += 1
            continue
        passages = put(matter, full).passages
        if any(right(p, file, words) for p in passages):
            follow["right"] += 1
        elif passages:
            follow["other_passage"].append({"question": question, "understood_as": full})
        else:
            follow["no_answer"] += 1
    seconds.sort()
    return {
        "no_answer_in_the_files": len(UNANSWERABLE[name]),
        "wrong_answers": len(wrong),
        "answer_in_the_files": len(ANSWERABLE[name]),
        "right": len(ANSWERABLE[name]) - len(missed),
        "only_other_passages": others,
        "median_seconds": round(seconds[len(seconds) // 2], 1),
        "slowest_seconds": round(seconds[-1], 1),
        "wrong": wrong,
        "missed": missed,
        "follow_ups": follow,
    }


def main() -> None:
    sets = ["practice", "held_out", "long"]
    parser = argparse.ArgumentParser()
    parser.add_argument("name", help="which computer this is, for the name of the result file")
    parser.add_argument("sets", nargs="*", metavar="set", help=f"{', '.join(sets)} (default: all)")
    parser.add_argument(
        "--model", type=Path, default=settings.models_dir() / install.LANGUAGE_MODEL.name
    )
    options = parser.parse_args()
    if unknown := set(options.sets) - set(sets):
        parser.error(f"there is no set called {', '.join(sorted(unknown))}")
    program, embedders = llm.find_server(settings.home()), load_embedder()
    if not (program and embedders and options.model.exists()):
        parser.exit(1, "Run `k-ethical setup` and install llama.cpp first.\n")
    model = llm.start(program, options.model)
    out = ROOT / "results" / f"answers-{options.name}.json"
    code = measured.fingerprint("answers")
    # Sets can be measured one at a time: the results of the others stay in the file.
    result = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    result |= {
        "model": options.model.name,
        "machine": f"{platform.system()} {platform.machine()}",
    }
    with tempfile.TemporaryDirectory() as folder:
        for name in options.sets or sets:
            firm = ROOT / "sample" / "firm"
            if name == "long":
                firm = Path(folder)
                long_files.write(firm)
            with Store(":memory:") as store:
                store.index_folder(firm, embedders[0])
                ids = {title.split()[0]: matter for matter, title, _ in store.matters()}
                result[name] = measure(
                    name, lambda m, q, s=store, i=ids: ask(s, q, [i[m]], embedders[1], model), model
                )
            result[name]["code"] = code
            print(name, json.dumps(result[name], indent=1), flush=True)
            out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
