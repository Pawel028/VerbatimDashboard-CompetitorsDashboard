"""Settings: where the files are and how hotels are put into categories. Change the numbers here,
then run `python build_pickle.py` again."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("COMPETITOR_DATA_DIR") or ROOT / "Data")
WORKBOOK_GLOB = "*Competitors*.xlsx"
PICKLE = Path(os.environ.get("COMPETITOR_PICKLE") or DATA_DIR / "competitor_data.pkl")

DEFAULT_RESORT = "La Cabana Beach & Spa"

# Price category: average room price per night in rupees. (name, from, up to but not including)
PRICE_BANDS = [("Budget", 0, 6_000), ("Mid-range", 6_000, 12_000), ("Premium", 12_000, float("inf"))]
NO_PRICE = "Price not listed"

# Rating category: average rating out of 5 after the review-site adjustment (see docs/data-file.md).
RATING_BANDS = [("Lower rated", 0, 4.5), ("Well rated", 4.5, 4.7), ("Top rated", 4.7, 5.01)]
FEW_REVIEWS = "Too few reviews"
MIN_REVIEWS = 10          # fewer reviews than this: no rating category


def workbook_path() -> Path:
    files = [p for p in DATA_DIR.glob(WORKBOOK_GLOB) if not p.name.startswith("~$")]
    if not files:
        raise FileNotFoundError(f"No '{WORKBOOK_GLOB}' workbook in {DATA_DIR}")
    return max(files, key=lambda p: p.stat().st_mtime)


PRICE_CATEGORIES = [b[0] for b in PRICE_BANDS] + [NO_PRICE]
RATING_CATEGORIES = [b[0] for b in RATING_BANDS[::-1]] + [FEW_REVIEWS]
