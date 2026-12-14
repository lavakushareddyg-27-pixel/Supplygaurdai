"""Provision local SQLite demo users from private environment values."""

import os
import sys

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.auth.routes import Registration
from backend.auth.security import hash_password, verify_password
from backend.database import create_database_engine, get_database_url
from backend.models import Role, User


def provision_demo_users() -> None:
    url = get_database_url()
    if os.getenv("SUPPLYGUARD_ENV", "local") != "local" or url.get_backend_name() != "sqlite":
        raise ValueError("Demo accounts require local SQLite.")
    engine = create_database_engine(url)
    try:
        with Session(engine) as db, db.begin():
            for role in Role:
                prefix = f"SUPPLYGUARD_DEMO_{role.name}"
                account = Registration(
                    email=os.environ[f"{prefix}_EMAIL"],
                    password=os.environ[f"{prefix}_PASSWORD"],
                    display_name="Demo " + role.value.replace("_", " ").title(),
                )
                password = account.password.get_secret_value()
                existing = db.scalar(select(User).where(func.lower(User.email) == account.email))
                if existing:
                    if existing.role != role or not verify_password(password, existing.password_hash):
                        raise ValueError("Demo account conflicts with an existing user.")
                    continue
                db.add(User(
                    email=account.email, display_name=account.display_name,
                    role=role, password_hash=hash_password(password),
                ))
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        provision_demo_users()
    except (KeyError, ValueError, SQLAlchemyError):
        print("Demo setup failed. Check local SQLite, migrations, credentials and email conflicts.", file=sys.stderr)
        raise SystemExit(1)
    print("All three local demo accounts are ready.")
