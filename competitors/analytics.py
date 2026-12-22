"""The numbers behind the charts: shares, and the resort against its competitors."""
from __future__ import annotations

import numpy as np
import pandas as pd

SENTIMENTS = ["Negative", "Neutral", "Positive"]
Z = 1.96            # 95% confidence


# ------------------------------------------------------------------ distributions
def share_table(df: pd.DataFrame, by: list[str], bucket: str, buckets: list) -> pd.DataFrame:
    """Long table with the share of each bucket inside each group. Shares of one group add up to 1."""
    n = df.groupby(by + [bucket]).size().unstack(bucket, fill_value=0).reindex(columns=buckets, fill_value=0)
    out = n.stack().rename("n").reset_index().rename(columns={bucket: "bucket"})
    out["share"] = out["n"] / out.groupby(by)["n"].transform("sum")
    out["bucket"] = out["bucket"].astype(str)
    return out


def distributions(reviews: pd.DataFrame, mentions: pd.DataFrame) -> pd.DataFrame:
    """Per hotel: star ratings, sentiment, review sites, and the tone of each theme."""
    sites = sorted(reviews["source"].unique())
    parts = [("stars", share_table(reviews, ["hotel_id"], "stars", [1, 2, 3, 4, 5])),
             ("sentiment", share_table(reviews, ["hotel_id"], "sentiment", SENTIMENTS)),
             ("review site", share_table(reviews, ["hotel_id"], "source", sites))]
    t = share_table(mentions, ["hotel_id", "theme"], "tone", SENTIMENTS)
    parts += [(f"tone: {theme}", g.drop(columns="theme")) for theme, g in t.groupby("theme")]
    return pd.concat([p.assign(distribution=name) for name, p in parts], ignore_index=True)[
        ["hotel_id", "distribution", "bucket", "n", "share"]]


# ----------------------------------------------------------- resort vs competitors
def site_weights(resort: pd.DataFrame, comp: pd.DataFrame) -> pd.Series:
    """Review sites both sides have, weighted by the resort's own mix.

    Guests complain more on Booking.com than on TripAdvisor, so competitors are measured on the
    same mix of sites as the resort. Sites with fewer than 5 reviews on either side are skipped."""
    a, b = resort["source"].value_counts(), comp["source"].value_counts()
    shared = [s for s in a.index if a[s] >= 5 and b.get(s, 0) >= 5]
    w = a.reindex(shared).astype(float)
    return w / w.sum() if len(w) else w


def like_for_like_mean(resort: pd.DataFrame, comp: pd.DataFrame, col: str) -> tuple[float, float]:
    """Average of a column for the resort and for the competitors on the same mix of sites."""
    resort, comp = resort[resort[col].notna()], comp[comp[col].notna()]
    w = site_weights(resort, comp)
    if w.empty:
        return float("nan"), float("nan")
    a = resort.groupby("source")[col].mean().reindex(w.index).astype(float)
    b = comp.groupby("source")[col].mean().reindex(w.index).astype(float)
    return float((a * w).sum()), float((b * w).sum())


def compare(reviews: pd.DataFrame, hits: pd.DataFrame, key: str, resort_id: int, comp_ids: list[int],
            names: list[str]) -> pd.DataFrame:
    """Share of reviews with a hit (for example a complaint) per theme or issue.

    reviews: the analysed reviews in scope. hits: rows with review_id and `key`; one review counts once.
    gap = resort share - competitor share, both on the resort's mix of sites, with a 95% interval."""
    ra, rb = reviews[reviews.hotel_id == resort_id], reviews[reviews.hotel_id.isin(comp_ids)]
    w = site_weights(ra, rb)
    cols = [key, "resort_n", "resort", "comp", "gap", "lo", "hi", "verdict"]
    if w.empty:
        return pd.DataFrame(columns=cols)
    hits = hits[[key, "review_id"]].drop_duplicates()
    src = reviews.set_index("review_id")["source"]
    na, nb = (d["source"].value_counts().reindex(w.index).astype(float) for d in (ra, rb))

    def counts(ids):
        h = hits[hits.review_id.isin(ids)]
        return h.groupby([key, h.review_id.map(src).rename("source")]).size().unstack(fill_value=0).reindex(
            index=names, columns=w.index, fill_value=0)

    ca, cb = counts(ra.review_id), counts(rb.review_id)
    pa, pb = ca / na, cb / nb
    a, b = (pa * w).sum(axis=1), (pb * w).sum(axis=1)

    def var(c, n):                          # +1/+2 keeps the interval honest when nobody complained
        p = (c + 1) / (n + 2)
        return ((p * (1 - p) / (n + 2)) * w ** 2).sum(axis=1)

    half = Z * np.sqrt(var(ca, na) + var(cb, nb))
    out = pd.DataFrame({"resort_n": ca.sum(axis=1), "resort": a, "comp": b, "gap": a - b})
    out["lo"], out["hi"] = out.gap - half, out.gap + half
    out["verdict"] = np.select([out.lo > 0, out.hi < 0], ["More complaints", "Fewer complaints"], "No clear difference")
    return out.rename_axis(key).reset_index()[cols]


def like_for_like_shares(resort: pd.DataFrame, comp: pd.DataFrame, col: str, buckets: list) -> pd.DataFrame:
    """Share of each bucket for the resort and the competitors on the same mix of sites (each column adds up to 1)."""
    w = site_weights(resort, comp)
    if w.empty:
        return pd.DataFrame(columns=["resort", "comp"])

    def side(d):
        s = d.groupby(["source", col]).size().unstack(fill_value=0).reindex(index=w.index, columns=buckets, fill_value=0)
        return s.div(s.sum(axis=1), axis=0).mul(w, axis=0).sum()
    return pd.DataFrame({"resort": side(resort), "comp": side(comp)})


def fix_first(reviews: pd.DataFrame, mentions: pd.DataFrame) -> pd.DataFrame:
    """The resort's own pain points: reviews with a complaint x how far their rating falls below its average."""
    neg = mentions[mentions.tone == "Negative"]
    d = neg.groupby("theme").agg(n=("review_id", "nunique"), rating=("final_rating", "mean"))
    d["drop"] = (reviews.final_rating.mean() - d.rating).clip(lower=.1)
    d["priority"] = d.n * d["drop"]
    return d.sort_values("priority", ascending=False)
