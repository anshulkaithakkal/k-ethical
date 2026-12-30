"""Measure the quote check on real judgments. Writes results/citations.json.

Takes up to three sentences from each judgment that we hold in full. Each must be found as it is, and must not be accepted
after one word is removed or a "not" is added. Needs `k-ethical setup`.
"""

import json
import random
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import measured

from k_ethical import settings
from k_ethical.cases import Cases
from k_ethical.citations import _find_quote
from k_ethical.quotes import tokens
from k_ethical.store import Store

PER_JUDGMENT = 3


def measure(path: str) -> tuple[Counter, list[str]]:
    counts: Counter = Counter()
    wrongly_found = []
    pick = random.Random(path)
    with Store(settings.cases_db()) as store:
        cases = Cases(store)
        judgment = cases.judgment(cases.by_path(path))
    if judgment is None or judgment.start is None:
        return counts, wrongly_found
    # Whole sentences only: a full stop after a digit is often part of a date.
    pattern = r"(?<=[a-z]\. )[A-Z][^.\u201c\u201d\"]{80,300}[a-z]\.(?=\s)"
    sentences = [" ".join(s.split()) for s in re.findall(pattern, judgment.text[judgment.start :])]
    for sentence in pick.sample(sentences, min(PER_JUDGMENT, len(sentences))):
        counts["true"] += 1
        counts["true_found"] += _find_quote(sentence, judgment)[0] == "judgment"
        words = sentence.split()
        at = pick.randrange(2, len(words) - 2)
        while not any(word[0].isalnum() for word in tokens(words[at]).words):
            at = pick.randrange(2, len(words) - 2)  # only a dash or a "(sic)" changes nothing
        changed = words[:at] + (words[at + 1 :] if pick.random() < 0.5 else ["not", *words[at:]])
        counts["altered"] += 1
        where = _find_quote(" ".join(changed), judgment)[0]
        if where == "judgment":
            counts["altered_accepted"] += 1
            wrongly_found.append(" ".join(changed))
        elif where != "missing":
            counts["altered_left_to_a_person"] += 1
    return counts, wrongly_found


def main() -> None:
    with Store(settings.cases_db()) as store:
        rows = store.db.execute("SELECT path FROM cases WHERE pages IS NOT NULL ORDER BY path")
        paths = [row[0] for row in rows]
        coverage = Cases(store).coverage()
    total: Counter = Counter()
    wrongly_found = []
    with ProcessPoolExecutor(4) as pool:
        for counts, found in pool.map(measure, paths, chunksize=20):
            total += counts
            wrongly_found += found
    keys = ("true", "true_found", "altered", "altered_accepted", "altered_left_to_a_person")
    result = {**coverage, **{k: total[k] for k in keys}}
    result["code"] = measured.fingerprint("citations")
    result["altered_quotes_accepted"] = wrongly_found
    out = Path(__file__).parent.parent / "results" / "citations.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
