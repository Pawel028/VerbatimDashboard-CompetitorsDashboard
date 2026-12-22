"""Settings: where the files are and how hotels are put into categories. Change the numbers here,
then run `python build_pickle.py` again."""
from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:      # only needed for a local .env file
    load_dotenv = None

ROOT = Path(__file__).resolve().parent.parent
if load_dotenv:
    load_dotenv(ROOT / ".env")

# On Render the data file lives on the persistent disk (COMPETITOR_DATA_DIR), never in git.
DATA_DIR = Path(os.environ.get("COMPETITOR_DATA_DIR") or ROOT / "Data")
WORKBOOK_GLOB = "*Competitors*.xlsx"
PICKLE = Path(os.environ.get("COMPETITOR_PICKLE") or DATA_DIR / "competitor_data.pkl")

# The same data as compressed text. Render's free plan has no disk, but it keeps "secret files" of up to
# 1 MB in total, which must be text. The dashboard uses it when there is no pickle.
DATA_TEXT = DATA_DIR / "competitor_data.txt"
SECRET_TEXT = Path("/etc/secrets/competitor_data.txt")
SECRET_LIMIT = 1_000_000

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

# ------------------------------------------------------------------ sign-in and upload
ON_RENDER = bool(os.environ.get("RENDER"))        # Render sets this itself
SECRET_KEY = os.environ.get("SECRET_KEY", "")
SESSION_MINUTES = int(os.environ.get("SESSION_MINUTES", "480"))
# Uploads need a place that survives a restart: a Render disk, or your own computer.
CAN_UPLOAD = not ON_RENDER or bool(os.environ.get("COMPETITOR_DATA_DIR"))
ADMINS = {a.strip() for a in os.environ.get("DASHBOARD_ADMINS", "").split(",") if a.strip()}


def users() -> dict[str, str]:
    """name -> password hash, from DASHBOARD_USERS='name=hash;name2=hash2'."""
    pairs = (p.strip().partition("=") for p in os.environ.get("DASHBOARD_USERS", "").split(";"))
    return {name.strip(): pw.strip() for name, _, pw in pairs if name.strip() and pw.strip()}


def has_data() -> bool:
    return PICKLE.exists() or SECRET_TEXT.exists()
