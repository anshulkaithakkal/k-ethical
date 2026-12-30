"""Measure the answers on the unseen questions. Writes results/unseen-NAME.json, where NAME says which computer this is.

Run this only for a decision that was written down before, and only once for each version of the app.
Whoever looks at the results and then changes the app needs new questions for the next decision.
It saves after each question, so it can go on after an interruption. It takes about an hour.

Needs `k-ethical setup`. Usage: python scripts/evaluate_unseen.py NAME
"""

import argparse
import json
import platform
import tempfile
import time
from pathlib import Path

import measured
from evaluate import right
from unseen_questions import ANSWERABLE, MATTERS, UNANSWERABLE

from k_ethical import install, llm, settings
from k_ethical.answer import ask
from k_ethical.cases import Cases
from k_ethical.search import load_embedder
from k_ethical.store import Store

ROOT = Path(__file__).parent.parent


def write(folder: Path) -> None:
    """Write each judgment as a text file into the folder of its matter."""
    with Store(settings.cases_db()) as store:
        cases = Cases(store)
        for matter, names in MATTERS.items():
            (folder / matter).mkdir(parents=True)
            for name in names:
                text = cases.judgment(cases.by_path(name)).text
                (folder / matter / f"{name}.txt").write_text(text, encoding="utf-8")


def stop_without_the_ai(answer) -> None:
    """Without the model the app shows plain search results. They must never count as answers."""
    if answer.passages and not answer.used_ai:
        raise SystemExit(f"Stopped, because the AI did not answer. {answer.note}")


def one(put, matter: str, question: str, file: str, words: str | None) -> dict:
    """Ask one question. `words` is None if the files do not answer it."""
    began = time.monotonic()
    answer = put(matter, question)
    seconds = round(time.monotonic() - began, 1)
    stop_without_the_ai(answer)
    offered = [f"{p.document}, {p.locator}" for p in answer.passages]
    if not offered:
        result = "nothing"
    elif words is not None and any(right(p, file, words) for p in answer.passages):
        result = "right"
    else:
        result = "wrong"
    return {
        "question": question,
        "answer_in_the_files": words is not None,
        "result": result,
        "seconds": seconds,
        "words": answer.words,
    }


def summary(asked: list[dict]) -> dict:
    there = [a for a in asked if a["answer_in_the_files"]]
    missing = [a for a in asked if not a["answer_in_the_files"]]
    seconds = sorted(a["seconds"] for a in asked)
    return {
        "no_answer_in_the_files": len(missing),
        "wrong_answers": sum(a["result"] == "wrong" for a in missing),
        "answer_in_the_files": len(there),
        "right": sum(a["result"] == "right" for a in there),
        "only_other_passages": sum(a["result"] == "wrong" for a in there),
        "median_seconds": seconds[len(seconds) // 2],
        "slowest_seconds": seconds[-1],
    }


def measure(put, done: list[dict], save) -> list[dict]:
    """Ask everything that is not in `done` yet, and save after each question."""
    known = {a["question"] for a in done}
    for matter, question, file, words in ANSWERABLE + [(*u[:3], None) for u in UNANSWERABLE]:
        if question not in known:
            done.append(one(put, matter, question, file, words))
            save(done)
    return done


def run(out: Path, about: dict, embedders, answer) -> None:
    """Ask everything with `answer(store, question, matters)`. Goes on where it stopped, if `about` is the same."""
    result = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    if any(result.get(key) != value for key, value in about.items()):
        result = dict(about)

    def save(asked: list[dict]) -> None:
        result["asked"] = asked
        part = out.with_suffix(".part")  # an interruption must not leave half a file
        part.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        part.replace(out)

    with tempfile.TemporaryDirectory() as folder, Store(":memory:") as store:
        write(Path(folder))
        store.index_folder(Path(folder), embedders[0])
        ids = {name: matter for matter, name, _ in store.matters()}
        asked = measure(lambda m, q: answer(store, q, [ids[m]]), result.get("asked", []), save)
    result["summary"] = summary(asked)
    save(asked)
    print(json.dumps(result["summary"], indent=1))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("name", help="which computer this is, for the name of the result file")
    options = parser.parse_args()
    program, embedders = llm.find_server(settings.home()), load_embedder()
    path = settings.models_dir() / install.LANGUAGE_MODEL.name
    if not (program and embedders and path.exists()):
        parser.exit(1, "Run `k-ethical setup` and install llama.cpp first.\n")
    about = {
        "model": path.name,
        "machine": f"{platform.system()} {platform.machine()}",
        "code": measured.fingerprint("unseen"),
    }
    model = llm.start(program, path)
    run(
        ROOT / "results" / f"unseen-{options.name}.json",
        about,
        embedders,
        lambda store, question, matters: ask(store, question, matters, embedders[1], model),
    )


if __name__ == "__main__":
    main()
