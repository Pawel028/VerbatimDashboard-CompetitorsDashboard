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
    everyone = headline(None)
    for hotel in HOTELS.hotel_id[HOTELS.hotel_id != dash_app.DEFAULT_ID]:
        assert headline([hotel]) == everyone, dash_app.NAME[hotel]
