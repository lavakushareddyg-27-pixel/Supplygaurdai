from collections import OrderedDict
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from threading import BoundedSemaphore, Lock
from time import monotonic

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from argon2.low_level import Type
import jwt
from sqlalchemy import delete
from sqlalchemy.orm import Session

from backend.config import Settings
from backend.models import AuthSession, Role, User


COOKIE_NAME = "supplyguard_session"
ISSUER = "supplyguard-api"
AUDIENCE = "supplyguard-workspace"
_HASHER = PasswordHasher(type=Type.ID, memory_cost=65536, time_cost=3, parallelism=2)
_DUMMY_HASH = _HASHER.hash(token_urlsafe(32))
# Bound concurrent Argon2 allocations in each FastAPI worker.
_HASH_SLOTS = BoundedSemaphore(4)

COMMON = ("dashboard", "suppliers", "products", "inventory", "orders", "disruptions",
          "agent-activity", "analytics", "reports")
PURCHASING = ("procurement", "negotiations", "documents")
WORKSPACES = {
    Role.ANALYST: COMMON,
    Role.PROCUREMENT_MANAGER: COMMON + PURCHASING,
    Role.ADMINISTRATOR: COMMON + PURCHASING + ("settings",),
}


class LoginAttempts:
    """Limit failed attempts per email in this API worker for five minutes."""

    def __init__(self) -> None:
        self._entries: OrderedDict[str, tuple[float, int]] = OrderedDict()
        self._lock = Lock()

    def reserve(self, email: str) -> bool:
        now = monotonic()
        with self._lock:
            end, count = self._entries.get(email, (0, 0))
            if now >= end:
                end, count = now + 300, 0
            if count >= 8:
                return False
            self._entries[email] = end, count + 1
            self._entries.move_to_end(email)
            if len(self._entries) > 10_000:
                self._entries.popitem(last=False)
            return True

    def clear(self, email: str) -> None:
        with self._lock:
            self._entries.pop(email, None)


def hash_password(password: str) -> str:
    with _HASH_SLOTS:
        return _HASHER.hash(password)


def verify_password(password: str, stored_hash: str | None) -> bool:
    try:
        # Unknown and unprovisioned accounts still incur an Argon2 verification.
        with _HASH_SLOTS:
            return _HASHER.verify(stored_hash or _DUMMY_HASH, password) and bool(stored_hash)
    except (VerificationError, InvalidHashError):
        return False


def issue_session(db: Session, user: User, settings: Settings) -> tuple[str, int]:
    now = datetime.now(UTC).replace(microsecond=0)
    expires = now + timedelta(minutes=settings.session_minutes)
    session_id = token_urlsafe(32)
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
    db.add(AuthSession(id=session_id, user_id=user.id, expires_at=expires))
    token = jwt.encode(
        {
            "sub": str(user.id),
            "jti": session_id,
            "iat": now,
            "exp": expires,
            "iss": ISSUER,
            "aud": AUDIENCE,
        },
        settings.jwt_secret,
        algorithm="HS256",
    )
    return token, int(expires.timestamp())


def decode_session(token: str, settings: Settings) -> dict:
    return jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=["HS256"],
        issuer=ISSUER,
        audience=AUDIENCE,
        options={"require": ["exp", "iat", "sub", "jti", "iss", "aud"]},
    )
