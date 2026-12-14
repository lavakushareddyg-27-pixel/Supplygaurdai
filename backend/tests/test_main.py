from collections.abc import Iterator

from fastapi.testclient import TestClient
import pytest

from backend.config import Settings
from backend.main import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(Settings())) as test_client:
        yield test_client


def test_root(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {"name": "SupplyGuard AI", "docs": "/docs"}


def test_health(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_swagger_and_openapi(client: TestClient) -> None:
    docs = client.get("/docs")
    schema = client.get("/openapi.json")

    assert docs.status_code == 200
    assert "Swagger UI" in docs.text
    assert schema.status_code == 200
    assert {"/", "/api/v1/health"} <= schema.json()["paths"].keys()


@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://127.0.0.1:3000"])
def test_cors_allows_local_frontend(client: TestClient, origin: str) -> None:
    response = client.options(
        "/api/v1/health",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin


def test_environment_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUPPLYGUARD_APP_NAME", "SupplyGuard Test")
    monkeypatch.setenv("SUPPLYGUARD_LOG_LEVEL", "warning")
    monkeypatch.setenv("SUPPLYGUARD_CORS_ORIGINS", " http://localhost:4000, ")
    settings = Settings.from_environment()

    assert settings.log_level == "WARNING"
    assert settings.cors_origins == ("http://localhost:4000",)
    with TestClient(create_app(settings)) as test_client:
        assert test_client.get("/").json()["name"] == "SupplyGuard Test"
        response = test_client.get("/api/v1/health", headers={"Origin": "http://localhost:3000"})
        assert "access-control-allow-origin" not in response.headers


def test_unexpected_error_is_logged_and_redacted(caplog: pytest.LogCaptureFixture) -> None:
    app = create_app(Settings())

    @app.get("/error")
    async def fail() -> None:
        raise RuntimeError("internal test detail")

    with TestClient(app, raise_server_exceptions=False) as test_client:
        response = test_client.get("/error")

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "Unhandled error while handling GET /error" in caplog.text
