import pytest

from competitors import config, schema


@pytest.fixture(scope="session")
def bundle():
    """The final data file, exactly as the dashboard loads it."""
    if not config.PICKLE.exists():
        pytest.fail("Data/competitor_data.pkl is missing. Run: python build_pickle.py")
    return schema.load()


@pytest.fixture(scope="session")
def tables(bundle):
    return bundle["tables"]
