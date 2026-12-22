"""Excel workbook -> the tables of the data file."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import analytics, config, nlp

SUBS = {"sub_value": "Value", "sub_rooms": "Rooms", "sub_location": "Location", "sub_cleanliness": "Cleanliness",
        "sub_service": "Service", "sub_sleep": "Sleep Quality"}


def _traveller(raw) -> str | None:
    s = str(raw).lower()
    for word, name in (("family", "Family"), ("couple", "Couple"), ("friends", "Friends / group"), ("group", "Friends / group"),
                       ("solo", "Solo"), ("business", "Business")):
        if word in s:
            return name
    return None


def _owner_replied(source: str, raw) -> bool:
    if not isinstance(raw, str) or not raw.strip():
        return False
    # TripAdvisor's cell can hold only the notice "Review collected in partnership with ..."
    return "Response from" in raw if source == "TripAdvisor" and "collected in partnership" in raw else True


def _band(value, bands):
    return next(name for name, lo, hi in bands if lo <= value < hi)


def adjusted_ratings(reviews: pd.DataFrame) -> pd.Series:
    """Average rating per hotel as if every hotel had the same mix of review sites.

    The same hotel scores lower on Booking.com than on TripAdvisor, and some hotels have reviews
    from only one of them. The model is: points lost (5 - rating) = hotel level x site level. It is
    fitted so that each hotel's and each site's total points lost match the data, then every hotel
    gets the site level of the overall mix. The result can never pass 5."""
    lost = (5 - reviews["final_rating"]).groupby([reviews["hotel_id"], reviews["source"]]).sum().unstack(fill_value=0)
    n = reviews.groupby(["hotel_id", "source"]).size().unstack(fill_value=0)
    site = pd.Series(1.0, index=n.columns)
    for _ in range(200):
        hotel = lost.sum(axis=1) / (n * site).sum(axis=1)
        site = lost.sum() / n.mul(hotel, axis=0).sum()
    return 5 - hotel * (site * n.sum() / n.to_numpy().sum()).sum()


def _reviews(raw: pd.DataFrame) -> pd.DataFrame:
    cleaned = [nlp.clean_text(t) for t in raw["text"]]
    r = pd.DataFrame({
        "review_id": raw["review_id"].astype("int64"),
        "hotel_id": raw["hotel_id"].astype("int64"),
        "hotel": raw["hotel"].str.strip(),
        "source": raw["source"].str.strip(),
        "date": pd.to_datetime(raw["review_date"]),
        # Out-of-10 scores are halved; Booking.com's 1/10 becomes 0.5 and counts as 1 star.
        "final_rating": (raw["rating_native"] / raw["rating_scale"] * 5).clip(1, 5).astype(float),
        "title": raw["title"].fillna("").astype(str),
        "text": [t for t, _ in cleaned],
        "english": [e for _, e in cleaned],
        "traveller": raw["traveller_type"].map(_traveller),
        "owner_replied": [_owner_replied(s, o) for s, o in zip(raw["source"], raw["owner_response"])],
    })
    r["analysed"] = r["english"] & (r["text"].str.len() > 0)
    r["sentiment"] = r["final_rating"].map(nlp.sentiment)
    r["stars"] = np.floor(r["final_rating"] + .5).clip(1, 5).astype("int64")
    sub = raw["sub_ratings"].fillna("")
    for col, label in SUBS.items():
        r[col] = pd.to_numeric(sub.str.extract(rf"{label}: (\d(?:\.\d)?)")[0], errors="coerce")
    return r.reset_index(drop=True)


def _hotels(raw: pd.DataFrame, reviews: pd.DataFrame) -> pd.DataFrame:
    g = reviews.groupby("hotel_id")
    h = pd.DataFrame({"hotel_id": raw["hotel_id"].astype("int64"), "hotel": raw["hotel"].str.strip(),
                      "layer": raw["layer"].astype("int64"),
                      "avg_room_price": pd.to_numeric(raw["avg_room_price_per_night_inr"], errors="coerce"),
                      "price_samples": pd.to_numeric(raw["n_price_samples"], errors="coerce").fillna(0).astype("int64")})
    h["n_reviews"] = h["hotel_id"].map(g.size()).fillna(0).astype("int64")
    h["n_analysed"] = h["hotel_id"].map(g["analysed"].sum()).fillna(0).astype("int64")
    h["avg_rating"] = h["hotel_id"].map(g["final_rating"].mean())
    h["adjusted_rating"] = h["hotel_id"].map(adjusted_ratings(reviews)).round(2)   # as shown, so categories match what is on screen
    h["price_category"] = [config.NO_PRICE if p != p else _band(p, config.PRICE_BANDS) for p in h["avg_room_price"]]
    h["rating_category"] = [config.FEW_REVIEWS if n < config.MIN_REVIEWS else _band(r, config.RATING_BANDS)
                            for n, r in zip(h["n_reviews"], h["adjusted_rating"])]
    h["category"] = h["price_category"] + " · " + h["rating_category"]
    return h


def build(path: Path) -> dict[str, pd.DataFrame]:
    """All tables of the data file. Hotels without a single review are left out."""
    book = pd.read_excel(path, sheet_name=["Hotels", "Reviews 2026"])
    reviews = _reviews(book["Reviews 2026"])
    hotels = _hotels(book["Hotels"], reviews)
    hotels = hotels[hotels["n_reviews"] > 0].reset_index(drop=True)

    themes, issues = [], []
    for rid, hid, src, rating, text in reviews.loc[reviews["analysed"], ["review_id", "hotel_id", "source", "final_rating", "text"]].itertuples(index=False):
        base = {"review_id": rid, "hotel_id": hid, "source": src, "final_rating": rating}
        t, i = nlp.analyse(text, rating)
        themes += [{**base, **row} for row in t]
        issues += [{**base, **row} for row in i]
    mentions, issues = pd.DataFrame(themes), pd.DataFrame(issues)
    return {"hotels": hotels, "reviews": reviews, "mentions": mentions, "issues": issues,
            "distributions": analytics.distributions(reviews, mentions)}
