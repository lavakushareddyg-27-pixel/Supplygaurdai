"""Optional isolated PostgreSQL schemas for all tests using the catalog client."""
import secrets

import pytest
from sqlalchemy import text

from backend.database import create_database_engine


@pytest.fixture
def catalog_url(tmp_path):
    from os import getenv

    base = getenv("SUPPLYGUARD_TEST_POSTGRES")
    if not base:
        yield f"sqlite:///{tmp_path.as_posix()}/catalog.db"
        return
    engine = create_database_engine(base)
    assert engine.dialect.name == "postgresql"
    schema = "sg_test_" + secrets.token_hex(12)
    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    try:
        url = engine.url.update_query_dict({"options": "-csearch_path=" + schema})
        yield url.render_as_string(hide_password=False)
    finally:
        with engine.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        engine.dispose()
