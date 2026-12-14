import os
from pathlib import Path
import sqlite3
import sys

from sqlalchemy import MetaData, create_engine, event, text
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase


DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "supplyguard.db"


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def get_database_url(value: str | URL | None = None) -> URL:
    configured = os.environ.get("DATABASE_URL", "").strip() if value is None else value
    if not configured:
        return URL.create("sqlite+pysqlite", database=str(DEFAULT_DB_PATH))

    url = make_url(configured)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")
    if url.drivername not in {"sqlite", "sqlite+pysqlite", "postgresql+psycopg"}:
        raise ValueError("DATABASE_URL must use SQLite or PostgreSQL with psycopg.")
    return url


def create_database_engine(value: str | URL | None = None) -> Engine:
    url = get_database_url(value)
    if url.get_backend_name() == "sqlite":
        engine = create_engine(url, connect_args={"autocommit": False}, hide_parameters=True)
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
        return engine
    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 5}, hide_parameters=True)


def _enable_sqlite_foreign_keys(connection: sqlite3.Connection, _record: object) -> None:
    autocommit = connection.autocommit
    connection.autocommit = True
    try:
        connection.execute("PRAGMA foreign_keys = ON").close()
    finally:
        connection.autocommit = autocommit


def check_database_connection(engine: Engine) -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1")).scalar_one()


def main() -> int:
    try:
        engine = create_database_engine()
        try:
            check_database_connection(engine)
        finally:
            engine.dispose()
    except (SQLAlchemyError, ValueError):
        print("Database connection failed. Check DATABASE_URL and database availability.", file=sys.stderr)
        return 1

    print(f"Database connection OK ({engine.dialect.name}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
