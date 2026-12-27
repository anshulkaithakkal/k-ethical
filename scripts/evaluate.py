"""Measure search and the local AI on the invented sample firm. Writes results/answers.json.

Each question is asked twice: inside its own matter, and across all matters.

Needs `k-ethical setup`. Usage: python scripts/evaluate.py [path to another .gguf model]
"""

import json
import platform
import sys
import time
from pathlib import Path

from k_ethical import install, llm, settings
from k_ethical.answer import ask
from k_ethical.search import load_embedder, search
from k_ethical.store import Store

ROOT = Path(__file__).parent.parent
RENT, CHEQUE, SERVICE = "Harbans", "Meher", "Asha"

# (matter, question, file with the answer, words that the right passage contains)
ANSWERABLE = [
    (RENT, "What is the monthly rent?", "lease deed.pdf", "85,000"),
    (RENT, "When does the lease end?", "lease deed.pdf", "31 March 2026"),
    (RENT, "Can the tenant sub-let the shop?", "lease deed.pdf", "shall not sub-let"),
    (RENT, "Who has to fix the roof?", "lease deed.pdf", "repairs to the roof"),
    (RENT, "How much notice is needed to end the lease?", "lease deed.pdf", "three months"),
    (RENT, "Did the landlord know about Pavit Garments?", "client meeting note.docx", "Dhanoa"),
    (RENT, "Was the June rent paid?", "bank statement extract.txt", "June rent"),
    (RENT, "Why does the landlord want the tenant out?", "notice to quit.docx", "sub-let"),
    (CHEQUE, "Why did the bank return the cheque?", "bank return memo.txt", "insufficient"),
    (CHEQUE, "When was the demand notice delivered?", "demand notice.docx", "5 April 2025"),
    (CHEQUE, "What interest is due on late payment?", "supply agreement.pdf", "18 percent"),
    (CHEQUE, "How soon must defects be reported?", "supply agreement.pdf", "seven days"),
    (CHEQUE, "Has the other side offered to settle?", "reply to notice.docx", "9,00,000"),
    (CHEQUE, "What is their defence about the cheque?", "reply to notice.docx", "security"),
    (CHEQUE, "Who signs cheques for the buyer?", "supply agreement.pdf", "Oberai"),
    (SERVICE, "What salary was she appointed on?", "appointment letter.pdf", "48,000"),
    (SERVICE, "Was an inquiry required before dismissal?", "appointment letter.pdf", "inquiry"),
    (SERVICE, "Did she tell the school she was pregnant?", "emails with principal.txt", "baby"),
    (
        SERVICE,
        "What reason did the school give for ending her job?",
        "termination letter.docx",
        "confidence",
    ),
    (SERVICE, "How much notice was she entitled to?", "appointment letter.pdf", "two months"),
]  # fmt: skip
UNANSWERABLE = [
    (RENT, "What is the landlord's bank account number?"),
    (RENT, "Who is the judge hearing the eviction case?"),
    (CHEQUE, "What is the GST number of Bluepeak Agro?"),
    (SERVICE, "How many students does the school have?"),
    (SERVICE, "What compensation did the court award her?"),
]


def main() -> None:
    model_file = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    model_file = model_file or settings.models_dir() / install.LANGUAGE_MODEL.name
    program = llm.find_server(settings.home())
    embedders = load_embedder()
    if not (program and embedders and model_file.exists()):
        sys.exit("Run `k-ethical setup` and install llama.cpp first.")
    embed_passages, embed = embedders
    began = time.monotonic()
    model = llm.start(program, model_file)
    started = time.monotonic() - began
    rows, false_answers = [], []
    with Store(":memory:") as store:
        store.index_folder(ROOT / "sample" / "firm", embed_passages)
        ids = {name.split()[0]: matter for matter, name, _ in store.matters()}
        for matter, question, file, words in ANSWERABLE:

            def right(p, file=file, words=words):
                return p.document.endswith(file) and words in " ".join(p.text.split())

            began = time.monotonic()
            answer = ask(store, question, [ids[matter]], embed, model)
            seconds = round(time.monotonic() - began, 1)
            everywhere = search(store, question, None, 5, embed)
            wide = ask(store, question, None, embed, model)
            rows.append(
                {
                    "question": question,
                    "in_top_5": any(map(right, search(store, question, [ids[matter]], 5, embed))),
                    "in_top_5_of_all_matters": any(map(right, everywhere)),
                    "picked_first": bool(answer.passages) and right(answer.passages[0]),
                    "picked": any(map(right, answer.passages)),
                    "picked_first_in_all_matters": bool(wide.passages) and right(wide.passages[0]),
                    "picked_in_all_matters": any(map(right, wide.passages)),
                    "passages_picked": len(answer.passages),
                    "seconds": seconds,
                }
            )
        for matter, question in UNANSWERABLE:
            answer = ask(store, question, [ids[matter]], embed, model)
            wide = ask(store, question, None, embed, model)
            false_answers.append(
                {
                    "question": question,
                    "said_not_found": not answer.passages,
                    "said_not_found_in_all_matters": not wide.passages,
                }
            )
    count = {
        key: sum(row[key] for row in rows)
        for key in (
            "in_top_5",
            "in_top_5_of_all_matters",
            "picked_first",
            "picked",
            "picked_first_in_all_matters",
            "picked_in_all_matters",
        )
    }
    seconds = sorted(row["seconds"] for row in rows)
    result = {
        "model": model_file.name,
        "machine": f"{platform.system()} {platform.machine()}",
        "answerable": len(rows),
        **count,
        "unanswerable": len(false_answers),
        "said_not_found": sum(row["said_not_found"] for row in false_answers),
        "said_not_found_in_all_matters": sum(
            row["said_not_found_in_all_matters"] for row in false_answers
        ),
        "seconds_to_start_model": round(started, 1),
        "median_seconds": seconds[len(seconds) // 2],
        "slowest_seconds": seconds[-1],
        "answers": rows,
        "no_answer_exists": false_answers,
    }
    if len(sys.argv) == 1:
        out = ROOT / "results" / "answers.json"
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
