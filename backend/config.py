from dataclasses import dataclass, field
import os
import secrets
from pathlib import Path

from dotenv import dotenv_values

LOCAL_ENV = Path(__file__).resolve().parents[1] / ".env"


def local_values():
    try:
        return dotenv_values(LOCAL_ENV, encoding="utf-8-sig", interpolate=False)
    except (OSError, UnicodeError):
        return {}


LOCAL_FRONTEND_ORIGINS = ("http://localhost:3000", "http://127.0.0.1:3000")
LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


@dataclass(frozen=True)
class Settings:
    app_name: str = "SupplyGuard AI"
    log_level: str = "INFO"
    cors_origins: tuple[str, ...] = LOCAL_FRONTEND_ORIGINS
    jwt_secret: str = field(default_factory=lambda: secrets.token_urlsafe(48), repr=False)
    session_minutes: int = 30
    secure_cookie: bool = False
    groq_api_key: str = field(default="", repr=False)
    groq_model: str = "openai/gpt-oss-20b"
    read_local_key: bool = False
    automation_token: str = field(default="", repr=False)

    @property
    def provider_key(self) -> str:
        if self.read_local_key and not self.groq_api_key:
            return (local_values().get("GROQ_API_KEY") or "").strip()
        return self.groq_api_key

    def __post_init__(self) -> None:
        if len(self.jwt_secret.encode()) < 32:
            raise ValueError("SUPPLYGUARD_JWT_SECRET requires at least 32 bytes.")
        if not 1 <= self.session_minutes <= 1440:
            raise ValueError("SUPPLYGUARD_SESSION_MINUTES must be between 1 and 1440.")
        if "*" in self.cors_origins:
            raise ValueError("Use explicit frontend origins for credentialed requests.")

    @classmethod
    def from_environment(cls) -> "Settings":
        log_level = os.getenv("SUPPLYGUARD_LOG_LEVEL", "INFO").strip().upper()
        if log_level not in LOG_LEVELS:
            raise ValueError("SUPPLYGUARD_LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR, or CRITICAL")

        origins = os.getenv("SUPPLYGUARD_CORS_ORIGINS", ",".join(LOCAL_FRONTEND_ORIGINS))
        environment = os.getenv("SUPPLYGUARD_ENV", "local").strip().lower()
        if environment not in {"local", "production"}:
            raise ValueError("SUPPLYGUARD_ENV must be local or production.")
        secret = os.getenv("SUPPLYGUARD_JWT_SECRET", "").strip()
        if environment == "production" and not secret:
            raise ValueError("Production requires SUPPLYGUARD_JWT_SECRET.")
        local = local_values() if environment == "local" else {}
        return cls(
            app_name=os.getenv("SUPPLYGUARD_APP_NAME", "SupplyGuard AI"),
            log_level=log_level,
            cors_origins=tuple(origin.strip() for origin in origins.split(",") if origin.strip()),
            jwt_secret=secret or secrets.token_urlsafe(48),
            secure_cookie=environment == "production",
            groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
            read_local_key=environment == "local" and "GROQ_API_KEY" not in os.environ
            and os.getenv("SUPPLYGUARD_LOCAL_ONLY") != "1",
            groq_model=(os.getenv("GROQ_MODEL", local.get("GROQ_MODEL")) or "").strip() or cls.groq_model,
            automation_token=(os.getenv("SUPPLYGUARD_AUTOMATION_TOKEN",
                                        local.get("SUPPLYGUARD_AUTOMATION_TOKEN")) or "").strip(),
            session_minutes=int(os.getenv("SUPPLYGUARD_SESSION_MINUTES", "30")),
        )
