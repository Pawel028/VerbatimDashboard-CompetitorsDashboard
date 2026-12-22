"""Every page opens for every resort, and the filters do what they say."""
import pytest

import app as dash_app
from competitors import config

HOTELS = dash_app.HOTELS


@pytest.mark.parametrize("path", list(dash_app.PAGES))
def test_page_opens_for_every_resort(path):
    for hotel in HOTELS.hotel_id:
        assert dash_app.render(path, hotel, None, None, None, None).children


@pytest.mark.parametrize("path", list(dash_app.PAGES))
@pytest.mark.parametrize("site", dash_app.SITES)
def test_page_opens_for_every_single_site(path, site):
    assert dash_app.render(path, dash_app.DEFAULT_ID, None, None, None, [site]).children


def test_the_resort_is_never_its_own_competitor():
    for hotel in HOTELS.hotel_id:
        assert hotel not in dash_app.Scope(hotel, None, None, None, None).comp_ids


def test_category_filters_limit_the_competitors():
    s = dash_app.Scope(dash_app.DEFAULT_ID, ["Premium"], ["Top rated"], None, None)
    assert len(s.comp) and set(s.comp.price_category) == {"Premium"} and set(s.comp.rating_category) == {"Top rated"}


def test_competitor_filter_and_its_options():
    options, kept, _ = dash_app.competitor_options(dash_app.DEFAULT_ID, ["Budget"], None, HOTELS.hotel_id.tolist())
    budget = set(HOTELS[HOTELS.price_category == "Budget"].hotel_id)
    assert {o["value"] for o in options} == set(kept) == budget
    one = [kept[0]]
    assert dash_app.Scope(dash_app.DEFAULT_ID, None, None, one, None).comp_ids == one


def test_empty_selection_shows_a_message():
    empty = [(p, r) for p in config.PRICE_CATEGORIES for r in config.RATING_CATEGORIES
             if dash_app.competitor_pool(dash_app.DEFAULT_ID, [p], [r]).empty]
    for p, r in empty:
        assert "No competitors" in str(dash_app.render("/", dash_app.DEFAULT_ID, [p], [r], None, None))


@pytest.mark.parametrize("side", ["a", "b"])
def test_quotes(side):
    assert dash_app.quotes(side, "Food & Dining", None, dash_app.DEFAULT_ID, None, None, None, None)
    assert dash_app.quotes(side, None, "Breakfast", dash_app.DEFAULT_ID, None, None, None, None)


def test_the_resorts_headline_numbers_do_not_depend_on_the_competitors():
    def headline(chosen):
        row = dash_app.page_overview(dash_app.Scope(dash_app.DEFAULT_ID, None, None, chosen, None)).children[1]
        return [k.children[1].children for k in row.children[:4]]       # rating, complaints, replies, price

    def fixed_bars(chosen):
        s = dash_app.Scope(dash_app.DEFAULT_ID, None, None, chosen, None)
        return dash_app.split(s.a, s.b, "sentiment", dash_app.an.SENTIMENTS)["all"].tolist() + dash_app.split(s.a, s.b, "stars", [5, 4, 3, 2, 1])["all"].tolist()
    everyone, bars = headline(None), fixed_bars(None)
    assert sum(bars) == pytest.approx(2)            # each of the two distributions adds up to 1
    for hotel in HOTELS.hotel_id[HOTELS.hotel_id != dash_app.DEFAULT_ID]:
        assert headline([hotel]) == everyone, dash_app.NAME[hotel]
        assert fixed_bars([hotel]) == bars, dash_app.NAME[hotel]


@pytest.mark.parametrize("resort", [dash_app.DEFAULT_ID, int(HOTELS.sort_values("n_reviews").hotel_id.iloc[-2])])
def test_the_resorts_dark_marks_do_not_depend_on_the_competitors(resort):
    """Every trace of the resort's own reviews, on every page, is the same for each choice of competitor."""
    name = dash_app.NAME[resort]
    fixed = {f"{name}, all reviews", f"{dash_app.ch.short(name, 24)}, all reviews"}

    def graphs(node):
        if isinstance(node, dash_app.dcc.Graph):
            yield node.figure
        children = getattr(node, "children", None)
        for c in children if isinstance(children, (list, tuple)) else [children] if children is not None else []:
            yield from graphs(c)

    def marks(chosen):
        s = dash_app.Scope(resort, None, None, chosen, None)
        out = {}
        for page in (dash_app.page_overview, dash_app.page_pain, dash_app.page_drivers):
            for i, fig in enumerate(graphs(page(s))):
                for t in fig.data:
                    if t.name in fixed or (page is dash_app.page_drivers and t.name == name):
                        out[page.__name__, i, t.name] = dict(zip(map(str, t.x), t.y)) if t.type == "bar" else dict(zip(t.y, t.x))
        return out

    everyone = marks(None)
    assert len(everyone) >= 4                       # star ratings, issues, talk, praise (and sub-ratings where there are any)
    for hotel in HOTELS.hotel_id[HOTELS.hotel_id != resort]:
        assert marks([hotel]) == everyone, dash_app.NAME[hotel]
