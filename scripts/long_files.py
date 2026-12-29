"""Three matters with long files, for scripts/evaluate.py: public Supreme Court judgments.

The invented firm is so small that the model always sees every passage of a matter, so it cannot show
whether search works. A matter here has a few hundred passages, and the model sees six of them.
"""

from pathlib import Path

from k_ethical import settings
from k_ethical.cases import Cases
from k_ethical.store import Store

# The name of each judgment in the public data, which setup downloads.
MATTERS = {
    "Tenancy": [
        "2025_9_156_177",
        "2024_1_1105_1127",
        "2024_9_644_667",
        "2025_4_1753_1770",
        "2026_7_581_604",
    ],
    "Cheques": [
        "2025_9_1210_1228",
        "2025_9_1515_1538",
        "2024_8_121_139",
        "2025_4_573_602",
        "2025_1_40_61",
    ],
    "Service": [
        "2026_11_540_566",
        "2024_11_799_821",
        "2025_3_100_127",
        "2026_4_249_272",
        "2025_2_404_423",
    ],
}


def write(folder: Path) -> None:
    """Write each judgment as a text file into the folder of its matter."""
    with Store(settings.cases_db()) as store:
        cases = Cases(store)
        for matter, paths in MATTERS.items():
            (folder / matter).mkdir(parents=True)
            for path in paths:
                text = cases.judgment(cases.by_path(path)).text
                (folder / matter / f"{path}.txt").write_text(text, encoding="utf-8")
