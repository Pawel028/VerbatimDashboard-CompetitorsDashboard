"""The data file: what it must contain, how it is saved, checked and loaded.

    {"format": "competitor-dashboard", "version": 1, "source": workbook name, "built": date,
     "pandas_version": ..., "tables": {"hotels", "reviews", "mentions", "issues", "distributions"}}

save() refuses to write a file that does not pass validate(). docs/data-file.md describes the columns.
"""
from __future__ import annotations

import pickle
from pathlib import Path

import pandas as pd

from . import config, nlp
from .analytics import SENTIMENTS

FORMAT, VERSION = "competitor-dashboard", 1
SOURCES = ["TripAdvisor", "Booking.com", "MakeMyTrip", "Agoda", "Goibibo", "Google"]
TRAVELLERS = ["Family", "Couple", "Friends / group", "Solo", "Business"]
RATING = (1, 5)

# column -> (kind, may be empty, allowed values or (lowest, highest))
_SUB = ("float", True, RATING)
TABLES = {
    "hotels": {
        "hotel_id": ("int", False, None), "hotel": ("str", False, None), "layer": ("int", False, (0, 9)),
        "avg_room_price": ("float", True, (1, 1_000_000)), "price_samples": ("int", False, (0, 3)),
        "n_reviews": ("int", False, (1, 10**7)), "n_analysed": ("int", False, (0, 10**7)),
        "avg_rating": ("float", False, RATING), "adjusted_rating": ("float", False, RATING),
        "price_category": ("str", False, config.PRICE_CATEGORIES), "rating_category": ("str", False, config.RATING_CATEGORIES),
        "category": ("str", False, None)},
    "reviews": {
        "review_id": ("int", False, None), "hotel_id": ("int", False, None), "hotel": ("str", False, None),
        "source": ("str", False, SOURCES), "date": ("datetime", False, None), "final_rating": ("float", False, RATING),
        "stars": ("int", False, RATING), "sentiment": ("str", False, SENTIMENTS), "title": ("str", False, None),
        "text": ("str", False, None), "english": ("bool", False, None), "analysed": ("bool", False, None),
        "traveller": ("str", True, TRAVELLERS), "owner_replied": ("bool", False, None),
        "sub_value": _SUB, "sub_rooms": _SUB, "sub_location": _SUB, "sub_cleanliness": _SUB, "sub_service": _SUB,
        "sub_sleep": _SUB},
    "mentions": {
        "review_id": ("int", False, None), "hotel_id": ("int", False, None), "source": ("str", False, SOURCES),
        "final_rating": ("float", False, RATING), "theme": ("str", False, list(nlp.THEMES)),
        "polarity": ("float", False, (-1, 1)), "tone": ("str", False, SENTIMENTS), "snippet": ("str", False, None)},
    "issues": {
        "review_id": ("int", False, None), "hotel_id": ("int", False, None), "source": ("str", False, SOURCES),
        "final_rating": ("float", False, RATING), "issue": ("str", False, list(nlp.ISSUES)),
        "theme": ("str", False, list(nlp.THEMES)), "snippet": ("str", False, None)},
    "distributions": {
        "hotel_id": ("int", False, None), "distribution": ("str", False, None), "bucket": ("str", False, None),
        "n": ("int", False, (0, 10**7)), "share": ("float", False, (0, 1))},
}
_KIND = {"int": pd.api.types.is_integer_dtype, "float": pd.api.types.is_float_dtype, "bool": pd.api.types.is_bool_dtype,
         "datetime": pd.api.types.is_datetime64_any_dtype,
         "str": lambda s: s.dropna().map(lambda x: isinstance(x, str)).all()}


def validate(bundle) -> list[str]:
    """Problems found in a bundle; an empty list means it is valid."""
    if not isinstance(bundle, dict) or bundle.get("format") != FORMAT or bundle.get("version") != VERSION:
        return [f"not a '{FORMAT}' version {VERSION} file"]
    tables, bad = bundle.get("tables", {}), []
    for name, spec in TABLES.items():
        df = tables.get(name)
        if not isinstance(df, pd.DataFrame) or df.empty:
            bad.append(f"{name}: table missing or empty")
            continue
        for col, (kind, nullable, allowed) in spec.items():
            if col not in df:
                bad.append(f"{name}.{col}: column missing")
                continue
            s = df[col]
            if not nullable and s.isna().any():
                bad.append(f"{name}.{col}: {int(s.isna().sum())} empty value(s)")
            if not _KIND[kind](s):
                bad.append(f"{name}.{col}: should be {kind}, found {s.dtype}")
            elif isinstance(allowed, list) and not s.dropna().isin(allowed).all():
                bad.append(f"{name}.{col}: unexpected value(s) {sorted(set(s.dropna()) - set(allowed))[:5]}")
            elif isinstance(allowed, tuple) and not s.dropna().between(*allowed).all():
                bad.append(f"{name}.{col}: value(s) outside {allowed[0]} to {allowed[1]}")
    if bad:
        return bad
    h, r = tables["hotels"], tables["reviews"]
    for name, df, key in (("hotels", h, "hotel_id"), ("reviews", r, "review_id")):
        if df[key].duplicated().any():
            bad.append(f"{name}.{key}: duplicates")
    for name in ("reviews", "mentions", "issues", "distributions"):
        if not tables[name]["hotel_id"].isin(h["hotel_id"]).all():
            bad.append(f"{name}.hotel_id: hotel(s) not in the hotels table")
    for name in ("mentions", "issues"):
        if not tables[name]["review_id"].isin(r["review_id"]).all():
            bad.append(f"{name}.review_id: review(s) not in the reviews table")
    total = tables["distributions"].groupby(["hotel_id", "distribution"])["share"].sum()
    if ((total - 1).abs() > 1e-6).any():
        bad.append("distributions.share: some distributions do not add up to 1")
    return bad


def make_bundle(tables: dict, source: str) -> dict:
    return {"format": FORMAT, "version": VERSION, "source": source,
            "built": pd.Timestamp.now().strftime("%d %b %Y %H:%M"), "pandas_version": pd.__version__, "tables": tables}


def save(bundle: dict, path: Path) -> None:
    problems = validate(bundle)
    if problems:
        raise ValueError("Not saved, the data is not valid:\n  " + "\n  ".join(problems))
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "wb") as fh:
        pickle.dump(bundle, fh, protocol=4)
    tmp.replace(path)


def load(path: Path = config.PICKLE) -> dict:
    """Load the data file. Only open files you built yourself: a pickle can run code when it is opened."""
    if not Path(path).exists():
        raise FileNotFoundError(f"{path} not found. Run: python build_pickle.py")
    with open(path, "rb") as fh:
        try:
            bundle = pickle.load(fh)
        except Exception as e:      # usually a file made with another pandas version
            raise ValueError(f"{path} cannot be read with pandas {pd.__version__} ({e}). Run: python build_pickle.py") from e
    problems = validate(bundle)
    if problems:
        raise ValueError(f"{path} is not valid:\n  " + "\n  ".join(problems))
    return bundle
