"""Do the numbers in the data file make sense, and do they match the Excel workbook?"""
import numpy as np
import pandas as pd
import pytest

from competitors import analytics as an
from competitors import config, nlp


# ------------------------------------------------------------------ ratings
def test_final_rating_is_never_above_5_or_below_1(tables):
    for t in ("reviews", "mentions", "issues"):
        assert tables[t].final_rating.max() <= 5
        assert tables[t].final_rating.min() >= 1


def test_average_and_sub_ratings_stay_between_1_and_5(tables):
    h, r = tables["hotels"], tables["reviews"]
    values = pd.concat([h.avg_rating, h.adjusted_rating, r.filter(like="sub_").stack()]).dropna()     # not every guest gives sub-ratings
    assert values.between(1, 5).all()


def test_hotel_average_is_the_mean_of_its_reviews(tables):
    mean = tables["reviews"].groupby("hotel_id").final_rating.mean()
    h = tables["hotels"].set_index("hotel_id")
    np.testing.assert_allclose(h.avg_rating, mean.reindex(h.index))


def test_sentiment_and_stars_follow_the_rating(tables):
    r = tables["reviews"]
    assert (r.sentiment == r.final_rating.map(nlp.sentiment)).all()
    assert ((r.stars - r.final_rating).abs() <= .5).all()


# ------------------------------------------------------------------ distributions
def test_every_distribution_adds_up_to_1(tables):
    d = tables["distributions"]
    np.testing.assert_allclose(d.groupby(["hotel_id", "distribution"]).share.sum(), 1)
    assert d.share.between(0, 1).all()


@pytest.mark.parametrize("name", ["stars", "sentiment", "review site"])
def test_every_hotel_has_the_distribution_and_counts_match(tables, name):
    d = tables["distributions"]
    n = d[d.distribution == name].groupby("hotel_id").n.sum()
    expected = tables["hotels"].set_index("hotel_id").n_reviews
    assert n.reindex(expected.index).eq(expected).all()


def test_theme_tone_counts_match_the_mentions(tables):
    d = tables["distributions"]
    assert d[d.distribution.str.startswith("tone: ")].n.sum() == len(tables["mentions"])


# ------------------------------------------------------------------ categories
def test_price_and_rating_categories_match_their_limits(tables):
    for h in tables["hotels"].itertuples():
        if h.price_category == config.NO_PRICE:
            assert np.isnan(h.avg_room_price)
        else:
            lo, hi = next((a, b) for n, a, b in config.PRICE_BANDS if n == h.price_category)
            assert lo <= h.avg_room_price < hi
        if h.rating_category == config.FEW_REVIEWS:
            assert h.n_reviews < config.MIN_REVIEWS
        else:
            lo, hi = next((a, b) for n, a, b in config.RATING_BANDS if n == h.rating_category)
            assert lo <= h.adjusted_rating < hi and h.n_reviews >= config.MIN_REVIEWS


def test_category_limits_leave_no_gap():
    for bands in (config.PRICE_BANDS, config.RATING_BANDS):
        assert bands[0][1] == 0
        assert all(a[2] == b[1] for a, b in zip(bands, bands[1:]))


# ------------------------------------------------------------------ text analysis
def test_only_written_english_reviews_are_analysed(tables):
    r = tables["reviews"]
    assert (r.analysed == (r.english & r.text.str.len().gt(0))).all()
    assert set(tables["mentions"].review_id) <= set(r[r.analysed].review_id)


def test_negative_tone_has_its_words_and_other_tones_do_not(tables):
    m = tables["mentions"]
    assert (m.snippet.str.len().gt(0) == m.tone.eq("Negative")).all()


def test_every_issue_is_also_a_complaint_about_its_theme(tables):
    neg = tables["mentions"].query("tone == 'Negative'")
    pairs = set(zip(neg.review_id, neg.theme))
    assert set(zip(tables["issues"].review_id, tables["issues"].theme)) <= pairs


def test_low_ratings_come_with_more_complaints(tables):
    """The words and the stars are separate signals: they must agree."""
    r = tables["reviews"].query("analysed")
    bad = r.review_id.isin(tables["mentions"].query("tone == 'Negative'").review_id)
    assert bad[r.final_rating <= 2].mean() > .8
    assert bad[r.final_rating == 5].mean() < .1


@pytest.mark.parametrize("text, theme, tone", [
    ("The food was delicious", "Food & Dining", "Positive"),
    ("The food was not good", "Food & Dining", "Negative"),
    ("Khana accha nahi tha, food bekar", "Food & Dining", "Negative"),
    ("Great stay but the bathroom was dirty", "Rooms & Cottages", "Negative"),
    ("Rooms, food and service were excellent", "Rooms & Cottages", "Positive"),
    ("No issues with the room at all", "Rooms & Cottages", "Positive"),
    ("The staff went out of their way for us", "Staff & Service", "Positive"),
    ("The AC was not working", "Repairs & Amenities", "Negative"),
    ("The room was not noisy", "Noise & Music", "Positive"),
])
def test_tone_of_simple_sentences(text, theme, tone):
    rows, _ = nlp.analyse(text, 4)
    assert {r["theme"]: r["tone"] for r in rows}[theme] == tone


def test_the_word_beach_in_a_hotel_name_is_not_an_opinion_about_the_beach():
    rows, _ = nlp.analyse("Would never recommend Riva Beach Resort", 1)
    assert "Beach & Location" not in {r["theme"] for r in rows}


# ------------------------------------------------------------------ resort against competitors
def _toy():
    """The resort is on site A only. Competitors complain exactly as much on A, and far more on B."""
    rows, hits, i = [], [], 0
    for hotel, site, n, bad in ((1, "A", 100, 10), (2, "A", 100, 10), (2, "B", 100, 80)):
        for k in range(n):
            i += 1
            rows.append({"review_id": i, "hotel_id": hotel, "source": site})
            if k < bad:
                hits.append({"review_id": i, "theme": "Food"})
    return pd.DataFrame(rows), pd.DataFrame(hits)


def test_comparison_uses_the_same_review_sites():
    r, h = _toy()
    row = an.compare(r, h, "theme", 1, [2], ["Food"]).iloc[0]
    assert row.resort == pytest.approx(.1) and row.comp == pytest.approx(.1)      # not (10 + 80) / 200
    assert row.verdict == "No clear difference"


def test_a_real_difference_is_found_in_the_right_direction():
    r, h = _toy()
    h = h[~h.review_id.between(1, 10)]                                            # the resort has no complaints now
    assert an.compare(r, h, "theme", 1, [2], ["Food"]).iloc[0].verdict == "Fewer complaints"


def test_like_for_like_shares_add_up_to_1(tables):
    r = tables["reviews"]
    for hotel in tables["hotels"].hotel_id:
        a, b = r[r.hotel_id == hotel], r[r.hotel_id != hotel]
        w = an.site_weights(a, b)
        if len(w):
            assert w.sum() == pytest.approx(1)
            np.testing.assert_allclose(an.like_for_like_shares(a, b, "sentiment", an.SENTIMENTS).sum(), 1)


# ------------------------------------------------------------------ against the workbook
@pytest.fixture(scope="module")
def workbook():
    try:
        return pd.read_excel(config.workbook_path(), sheet_name=["Hotels", "Reviews 2026"])
    except (FileNotFoundError, PermissionError) as e:
        pytest.skip(f"workbook not readable: {e}")


def test_no_review_is_lost_or_changed(tables, workbook):
    raw, r = workbook["Reviews 2026"].set_index("review_id"), tables["reviews"].set_index("review_id")
    assert set(raw.index) == set(r.index)
    raw = raw.reindex(r.index)
    np.testing.assert_allclose(r.final_rating, raw.rating_5.clip(1, 5))
    assert (r.hotel_id == raw.hotel_id).all() and (r.source == raw.source).all()


def test_only_hotels_without_reviews_are_left_out(tables, workbook):
    raw = workbook["Hotels"]
    left_out = set(raw.hotel_id) - set(tables["hotels"].hotel_id)
    assert not left_out & set(workbook["Reviews 2026"].hotel_id)
    h = tables["hotels"].set_index("hotel_id")
    prices = raw.set_index("hotel_id").avg_room_price_per_night_inr.reindex(h.index)
    np.testing.assert_allclose(h.avg_room_price, prices)
