"""Measure the answers on the invented sample firm. Writes results/answers.json.

The number that matters is wrong answers: a passage offered for a question that the files do not
answer. Each question is asked inside its own matter, as in the chat. Takes about ten minutes.

Needs `k-ethical setup`. Usage: python scripts/evaluate.py [practice | held_out]
"""

import json
import platform
import sys
import time
from pathlib import Path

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
    for matter, first, question, file, words in FOLLOW_UPS[name]:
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
    names = sys.argv[1:] or ["practice", "held_out"]
    model_file = settings.models_dir() / install.LANGUAGE_MODEL.name
    program, embedders = llm.find_server(settings.home()), load_embedder()
    if not (program and embedders and model_file.exists()):
        sys.exit("Run `k-ethical setup` and install llama.cpp first.")
    model = llm.start(program, model_file)
    result = {"model": model_file.name, "machine": f"{platform.system()} {platform.machine()}"}
    with Store(":memory:") as store:
        store.index_folder(ROOT / "sample" / "firm", embedders[0])
        ids = {name.split()[0]: matter for matter, name, _ in store.matters()}
        for name in names:
            result[name] = measure(
                name, lambda m, q: ask(store, q, [ids[m]], embedders[1], model), model
            )
            print(name, json.dumps(result[name], indent=1), flush=True)
    if len(names) == 2:
        out = ROOT / "results" / "answers.json"
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
