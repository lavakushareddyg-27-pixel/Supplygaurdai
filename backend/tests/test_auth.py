from pathlib import Path
from datetime import UTC, datetime, timedelta
import secrets
import time

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import jwt
import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.auth.demo import provision_demo_users
from backend.auth.security import COOKIE_NAME, decode_session
from backend.config import Settings
from backend.database import create_database_engine
from backend.main import create_app
from backend.models import AuthSession, PurchaseOrder, Role, User


API = "/api/v1/auth"
CONFIG = Path(__file__).resolve().parents[2] / "alembic.ini"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path.as_posix()}/test.db")
    monkeypatch.setenv("SUPPLYGUARD_ENV", "local")
    command.upgrade(Config(str(CONFIG)), "head")
    with TestClient(create_app(Settings())) as browser:
        yield browser


@pytest.fixture
def credentials():
    return {"email": "example.buyer@example.com", "password": secrets.token_urlsafe(24)}


def register(client, credentials):
    response = client.post(f"{API}/register", json={**credentials, "display_name": "Test Buyer"})
    assert response.status_code == 201
    return response


def test_registration_session_and_password_storage(client, credentials):
    response = register(client, credentials)
    info = response.json()
    assert info["role"] == "analyst"
    assert info["expires_at"] > time.time()
    assert "password" not in response.text
    assert client.cookies[COOKIE_NAME] not in response.text
    assert "httponly" in response.headers["set-cookie"].lower()
    assert "samesite=lax" in response.headers["set-cookie"].lower()
    assert response.headers["cache-control"] == "no-store"
    assert client.get(f"{API}/me").json() == info
    with Session(client.app.state.engine) as db:
        stored = db.get(User, info["id"])
        assert stored.password_hash.startswith("$argon2id$")
        assert credentials["password"] not in stored.password_hash
    client.post(f"{API}/logout")
    response = client.post(f"{API}/login", json={**credentials, "email": credentials["email"].upper()})
    assert response.status_code == 200
    assert response.json()["id"] == info["id"]


def test_invalid_credentials_return_generic_message(client, credentials):
    register(client, credentials)
    client.post(f"{API}/logout")
    wrong = client.post(f"{API}/login", json={**credentials, "password": secrets.token_urlsafe(20)})
    unknown = client.post(f"{API}/login", json={**credentials, "email": "other@example.com"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert COOKIE_NAME not in client.cookies


def test_throttling(client, credentials):
    for _ in range(8):
        assert client.post(f"{API}/login", json=credentials).status_code == 401
    assert client.post(f"{API}/login", json=credentials).status_code == 429


def test_disallow_privilege_escalation_and_redact_invalid_input(client, credentials):
    payload = {**credentials, "display_name": "Test"}
    for extra in ({"role": "administrator"}, {"role": "procurement_manager"}, {"is_admin": True}):
        response = client.post(f"{API}/register", json={**payload, **extra})
        assert response.status_code == 422
        assert credentials["password"] not in response.text
    short = secrets.token_urlsafe(5)
    response = client.post(f"{API}/register", json={**payload, "password": short})
    assert response.status_code == 422
    assert short not in response.text
    assert client.get(f"{API}/me").status_code == 401
    register(client, credentials)
    duplicate = client.post(f"{API}/register", json={**payload, "email": payload["email"].upper()})
    assert duplicate.status_code == 409


def test_missing_invalid_expired_and_revoked_tokens(client, credentials):
    for path in ("me", "access/dashboard", "access/settings"):
        assert client.get(f"{API}/{path}").status_code == 401
    register(client, credentials)
    token = client.cookies[COOKIE_NAME]
    settings = client.app.state.settings
    claims = decode_session(token, settings)
    expired = jwt.encode({**claims, "iat": int(time.time()) - 60, "exp": int(time.time()) - 1},
                         settings.jwt_secret, algorithm="HS256")
    invalid = jwt.encode(claims, secrets.token_urlsafe(48), algorithm="HS256")
    for bad in ("malformed", expired, invalid):
        client.cookies.clear()
        client.cookies.set(COOKIE_NAME, bad)
        assert client.get(f"{API}/me").status_code == 401
    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, token, domain="testserver.local")
    assert client.post(f"{API}/logout").status_code == 204
    assert COOKIE_NAME not in client.cookies
    client.cookies.set(COOKIE_NAME, token)
    assert client.get(f"{API}/me").status_code == 401
    assert client.post(f"{API}/logout").status_code == 204
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(AuthSession)) is None


def test_roles_are_checked_from_database_for_each_request(client, credentials):
    info = register(client, credentials).json()
    for role in Role:
        with client.app.state.engine.begin() as connection:
            connection.execute(update(User).where(User.id == info["id"]).values(role=role))
        assert client.get(f"{API}/me").json()["role"] == role
        for area in ("procurement", "negotiations"):
            assert client.get(f"{API}/access/{area}").status_code == (403 if role == Role.ANALYST else 200)
        assert client.get(f"{API}/access/settings").status_code == (200 if role == Role.ADMINISTRATOR else 403)
        assert client.get(f"{API}/access/dashboard").status_code == 200
        assert client.get(f"{API}/access/unknown").status_code == 403
    with pytest.raises(IntegrityError), client.app.state.engine.begin() as connection:
        connection.execute(update(User).values(role="other"))


def test_logout_only_revokes_current_session_and_database_expiry_is_enforced(client, credentials):
    first = register(client, credentials)
    first_token = first.cookies[COOKIE_NAME]
    assert client.post(f"{API}/login", json=credentials).status_code == 200
    assert client.post(f"{API}/logout").status_code == 204
    client.cookies.set(COOKIE_NAME, first_token)
    assert client.get(f"{API}/me").status_code == 200
    with client.app.state.engine.begin() as connection:
        connection.execute(update(AuthSession).values(expires_at=datetime.now(UTC) - timedelta(minutes=1)))
    assert client.get(f"{API}/me").status_code == 401


def test_secure_cookie_in_production(client, credentials):
    with TestClient(create_app(Settings(secure_cookie=True)), base_url="https://testserver") as browser:
        registered = register(browser, credentials)
        assert "secure" in registered.headers["set-cookie"].lower()
        assert browser.get(f"{API}/me").status_code == 200
        cleared = browser.post(f"{API}/logout")
        assert "secure" in cleared.headers["set-cookie"].lower()
        assert COOKIE_NAME not in browser.cookies


def test_untrusted_browser_origin(client, credentials):
    register(client, credentials)
    headers = {"Origin": "https://untrusted.example"}
    assert client.post(f"{API}/logout", headers=headers).status_code == 403
    assert client.post(f"{API}/login", headers=headers, json=credentials).status_code == 403
    assert client.get(f"{API}/me").status_code == 200


def test_production_requires_a_private_key(monkeypatch):
    monkeypatch.setenv("SUPPLYGUARD_ENV", "production")
    monkeypatch.delenv("SUPPLYGUARD_JWT_SECRET", raising=False)
    with pytest.raises(ValueError):
        Settings.from_environment()
    monkeypatch.setenv("SUPPLYGUARD_JWT_SECRET", secrets.token_urlsafe(5))
    with pytest.raises(ValueError):
        Settings.from_environment()
    monkeypatch.setenv("SUPPLYGUARD_JWT_SECRET", secrets.token_urlsafe(48))
    settings = Settings.from_environment()
    assert settings.secure_cookie
    assert settings.jwt_secret not in repr(settings)


def test_local_demo_accounts_are_repeatable_and_never_promote_existing_users(client, monkeypatch):
    for role in Role:
        monkeypatch.setenv(f"SUPPLYGUARD_DEMO_{role.name}_EMAIL", f"{role.value}@example.com")
        monkeypatch.setenv(f"SUPPLYGUARD_DEMO_{role.name}_PASSWORD", secrets.token_urlsafe(24))
    provision_demo_users()
    provision_demo_users()
    with Session(client.app.state.engine) as db:
        assert set(db.scalars(select(User.role))) == set(Role)
    monkeypatch.setenv("SUPPLYGUARD_DEMO_ADMINISTRATOR_EMAIL", "analyst@example.com")
    with pytest.raises(ValueError):
        provision_demo_users()
    monkeypatch.setenv("SUPPLYGUARD_ENV", "production")
    with pytest.raises(ValueError):
        provision_demo_users()


def test_upgrade_preserves_user_and_purchase_order(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path.as_posix()}/legacy.db")
    config = Config(str(CONFIG))
    command.upgrade(config, "0001")
    engine = create_database_engine()
    with engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO users (id, email, display_name) VALUES (7, 'legacy@example.com', 'Legacy')")
        connection.exec_driver_sql("INSERT INTO suppliers (id, code, name) VALUES (4, 'SYN', 'Test supplier')")
        connection.exec_driver_sql(
            "INSERT INTO purchase_orders (id, order_number, supplier_id, created_by_id, ordered_on, currency) "
            "VALUES (3, 'SYN-3', 4, 7, '2026-01-01', 'USD')"
        )
    command.upgrade(config, "head")
    with Session(engine) as db:
        buyer = db.get(PurchaseOrder, 3).created_by
        assert (buyer.id, buyer.display_name, buyer.role, buyer.password_hash) == (7, "Legacy", "analyst", None)
    with TestClient(create_app(Settings())) as api:
        account = {"email": "legacy@example.com", "password": secrets.token_urlsafe(24)}
        assert api.post(f"{API}/login", json=account).status_code == 401
        assert api.post(f"{API}/register", json={**account, "display_name": "Test"}).status_code == 409
    engine.dispose()
