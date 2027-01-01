import psycopg
import pytest

from src import basisdata, gudang


@pytest.fixture(scope="session")
def db():
    try:
        basisdata.admin().close()
    except psycopg.OperationalError:
        pytest.skip("database tidak berjalan (python -m src klaster-mulai)")
    yield
    gudang.tutup()
