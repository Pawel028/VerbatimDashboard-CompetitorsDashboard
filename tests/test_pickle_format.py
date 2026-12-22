"""Is the data file complete and well formed, and are broken files refused?"""
import copy

import pandas as pd
import pytest

from competitors import config, schema


def test_file_is_valid(bundle):
    assert schema.validate(bundle) == []


@pytest.mark.parametrize("table", list(schema.TABLES))
def test_columns_are_exactly_the_documented_ones(tables, table):
    assert set(tables[table].columns) == set(schema.TABLES[table])


def test_ids_are_unique_and_linked(tables):
    assert tables["hotels"].hotel_id.is_unique and tables["hotels"].hotel.is_unique
    assert tables["reviews"].review_id.is_unique
    assert set(tables["reviews"].hotel_id) == set(tables["hotels"].hotel_id)
    assert not tables["mentions"].duplicated(["review_id", "theme"]).any()
    assert not tables["issues"].duplicated(["review_id", "issue"]).any()


def test_save_and_load_give_the_same_data(bundle, tmp_path):
    schema.save(bundle, tmp_path / "copy.pkl")
    again = schema.load(tmp_path / "copy.pkl")
    for name, df in bundle["tables"].items():
        pd.testing.assert_frame_equal(df, again["tables"][name])


def _rating_above_5(t): t["reviews"].loc[0, "final_rating"] = 5.5
def _rating_below_1(t): t["reviews"].loc[0, "final_rating"] = 0.5
def _hotel_average_above_5(t): t["hotels"].loc[0, "adjusted_rating"] = 5.2
def _shares_not_1(t): t["distributions"].loc[0, "share"] = abs(t["distributions"].loc[0, "share"] - .3)
def _missing_column(t): t["reviews"].drop(columns="source", inplace=True)
def _missing_table(t): t.pop("mentions")
def _duplicate_review(t): t["reviews"].loc[1, "review_id"] = t["reviews"].loc[0, "review_id"]
def _unknown_hotel(t): t["mentions"].loc[0, "hotel_id"] = -1
def _unknown_category(t): t["hotels"].loc[0, "price_category"] = "Cheap"
def _empty_rating(t): t["reviews"].loc[0, "final_rating"] = float("nan")


@pytest.mark.parametrize("damage", [_rating_above_5, _rating_below_1, _hotel_average_above_5, _shares_not_1, _missing_column,
                                    _missing_table, _duplicate_review, _unknown_hotel, _unknown_category, _empty_rating])
def test_damaged_data_is_refused(bundle, tmp_path, damage):
    bad = {**bundle, "tables": {k: v.copy() for k, v in bundle["tables"].items()}}
    damage(bad["tables"])
    with pytest.raises(ValueError, match="Not saved"):
        schema.save(bad, tmp_path / "bad.pkl")
    assert not (tmp_path / "bad.pkl").exists()


def test_other_files_are_refused():
    assert schema.validate({"something": "else"})
    assert schema.validate(copy.copy([1, 2, 3]))


def test_text_version_holds_the_same_data_and_fits_render(bundle):
    text = schema.to_text(config.PICKLE.read_bytes())
    assert len(text) <= config.SECRET_LIMIT
    again = schema.from_text(text + "\r\n")        # pasting may add a line end
    for name, df in bundle["tables"].items():
        pd.testing.assert_frame_equal(df, again["tables"][name])


@pytest.mark.parametrize("cut", [lambda t: t[:-400], lambda t: t[400:], lambda t: "", lambda t: "hello"])
def test_incomplete_text_is_refused(cut):
    with pytest.raises(ValueError, match="incomplete or damaged"):
        schema.from_text(cut(schema.to_text(config.PICKLE.read_bytes())))
