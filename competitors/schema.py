"""The data file: what it must contain, how it is saved, checked and loaded.

    {"format": "competitor-dashboard", "version": 1, "source": workbook name, "built": date,
     "pandas_version": ..., "tables": {"hotels", "reviews", "mentions", "issues", "distributions"}}

save() refuses to write a file that does not pass validate(). docs/data-file.md describes the columns.
"""
from __future__ import annotations

import base64
import io
import lzma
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


# ---------------------------------------------------------------- safe loading
# Unpickling can run code, so the server only accepts the classes a pandas DataFrame
# needs. Anything else (os.system, eval, pandas.read_pickle, ...) is refused.
_BUILTINS = {"slice", "list", "dict", "set", "frozenset", "tuple", "complex", "bytearray", "object",
             "int", "float", "str", "bool", "bytes", "range"}
_PANDAS_MODULES = ("pandas._libs.", "pandas.core.arrays", "pandas.core.indexes", "pandas.core.internals",
                   "pandas.core.dtypes", "pandas.core.frame", "pandas.core.series", "pandas.arrays",
                   "pandas.core.sparse", "pandas.core.base")
_PANDAS_TOP = {"DataFrame", "Series", "Index", "RangeIndex", "DatetimeIndex", "MultiIndex", "Int64Dtype",
               "Int32Dtype", "Float64Dtype", "BooleanDtype", "StringDtype", "CategoricalDtype",
               "DatetimeTZDtype", "Categorical", "Timestamp", "Timedelta", "NaT", "ArrowDtype"}
_PANDAS_BLOCKED = ("io", "eval", "read_", "computation", "plotting", "util", "compat", "api", "tseries.holiday")
_NUMPY_NAMES = {"dtype", "ndarray", "_reconstruct", "_frombuffer", "scalar", "bool_", "datetime64",
                "timedelta64", "float64", "int64"}


def _allowed(module: str, name: str) -> bool:
    if module == "builtins":
        return name in _BUILTINS
    if module in ("copyreg",) and name in ("_reconstructor",):
        return True
    if module == "_codecs" and name == "encode":
        return True
    if module == "datetime" and name in ("datetime", "date", "timedelta", "timezone", "time"):
        return True
    if module == "collections" and name == "OrderedDict":
        return True
    if module == "zoneinfo" and name == "ZoneInfo":
        return True
    if module.split(".")[0] == "numpy":
        return name in _NUMPY_NAMES or name.endswith("DType") or module in ("numpy.dtypes",)
    if module == "pandas":
        return name in _PANDAS_TOP
    if module.startswith("pandas."):
        if any(b in module.split(".") or module.startswith(f"pandas.{b}") for b in _PANDAS_BLOCKED):
            return False
        return module.startswith(_PANDAS_MODULES) and not name.startswith(("read_", "eval", "to_"))
    return False


class UnsafePickle(pickle.UnpicklingError):
    pass


class _SafeUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if not _allowed(module, name):
            raise UnsafePickle(f"refused: the file asks for {module}.{name}, which a dashboard data file never needs")
        return super().find_class(module, name)


def read(raw: bytes) -> dict:
    """The bundle in the bytes of a data file. Raises ValueError when it is unsafe, unreadable or not valid."""
    try:
        bundle = _SafeUnpickler(io.BytesIO(raw)).load()
    except UnsafePickle as e:
        raise ValueError(str(e)) from e
    except Exception as e:                  # damaged, or made with another pandas version
        raise ValueError(f"cannot be read with pandas {pd.__version__} ({type(e).__name__}: {e})") from e
    problems = validate(bundle)
    if problems:
        raise ValueError("does not match the dashboard format:\n  " + "\n  ".join(problems))
    return bundle


def to_text(raw: bytes) -> str:
    """The bytes of a data file as compressed text, for Render's secret files."""
    return base64.b64encode(lzma.compress(raw, preset=9)).decode("ascii")


def from_text(text: str) -> dict:
    try:
        raw = lzma.decompress(base64.b64decode("".join(text.split()), validate=True))
    except (ValueError, lzma.LZMAError, EOFError) as e:
        raise ValueError("is incomplete or damaged. Copy the whole of Data/competitor_data.txt again.") from e
    return read(raw)


def load_current() -> dict:
    """What the dashboard shows: the data file, or on Render's free plan the secret file."""
    if not config.PICKLE.exists() and config.SECRET_TEXT.exists():
        try:
            return from_text(config.SECRET_TEXT.read_text(encoding="utf-8"))
        except ValueError as e:
            raise ValueError(f"{config.SECRET_TEXT} {e}") from e
    return load(config.PICKLE)


def load(path: Path = config.PICKLE) -> dict:
    if not Path(path).exists():
        raise FileNotFoundError(f"{path} not found. Run: python build_pickle.py")
    try:
        return read(Path(path).read_bytes())
    except ValueError as e:
        raise ValueError(f"{path} {e}\nRun: python build_pickle.py") from e
