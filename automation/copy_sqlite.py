"""One-time import of the existing demo into an empty local PostgreSQL database."""
from datetime import UTC, datetime

from sqlalchemy import func, select, text

from automation.local_stack import api_env
from backend.database import DEFAULT_DB_PATH, create_database_engine
from backend.models import Base


def normalized(row):
    return {k: v.replace(tzinfo=UTC) if isinstance(v, datetime) and not v.tzinfo else v for k, v in row.items()}


def copy_records():
    if not DEFAULT_DB_PATH.is_file():
        raise RuntimeError("No local SQLite database.")
    source = create_database_engine("sqlite:///" + DEFAULT_DB_PATH.as_posix())
    target = create_database_engine(api_env()["DATABASE_URL"])
    tables = Base.metadata.sorted_tables
    with source.connect() as src, target.begin() as dst:
        if src.scalar(text("SELECT version_num FROM alembic_version")) != dst.scalar(
                text("SELECT version_num FROM alembic_version")):
            raise RuntimeError("Migration versions differ.")
        if any(dst.scalar(select(func.count()).select_from(t)) for t in tables):
            raise RuntimeError("Destination is not empty. No records copied.")
        for table in tables:
            if table.name == "auth_sessions":
                continue
            query = select(table).order_by(*table.primary_key)
            rows = [normalized(row) for row in src.execute(query).mappings()]
            if rows:
                dst.execute(table.insert(), rows)
                if "id" in table.c:
                    sequence = dst.scalar(text("SELECT pg_get_serial_sequence(:name, 'id')"), {"name": table.name})
                    if sequence:
                        dst.execute(text("SELECT setval(CAST(:seq AS regclass), :value)"),
                                    {"seq": sequence, "value": max(r["id"] for r in rows)})
            if rows != [normalized(row) for row in dst.execute(query).mappings()]:
                raise RuntimeError(f"Verification failed for {table.name}")
            print(table.name, len(rows), "verified")
    source.dispose()
    target.dispose()


if __name__ == "__main__":
    copy_records()
