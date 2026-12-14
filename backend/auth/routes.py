from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import APIKeyCookie
from jwt import InvalidTokenError
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.auth.security import (
    COOKIE_NAME, WORKSPACES, decode_session, hash_password, issue_session, verify_password,
)
from backend.models import AuthSession, Role, User


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr = Field(max_length=254)
    password: SecretStr = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, email: str) -> str:
        return email.lower()


class Registration(Credentials):
    display_name: str = Field(min_length=1, max_length=120)
    password: SecretStr = Field(min_length=15, max_length=128)

    @field_validator("display_name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a display name.")
        return value.strip()

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("Enter a password.")
        return value


class SessionInfo(BaseModel):
    id: int
    email: str
    display_name: str
    role: Role
    expires_at: int
    workspaces: tuple[str, ...]


def check_origin(request: Request) -> None:
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        trusted = (*request.app.state.settings.cors_origins, str(request.base_url).rstrip("/"))
        if origin and origin not in trusted:
            raise HTTPException(403, "Untrusted request origin.")
        if not origin and request.headers.get("sec-fetch-site") == "cross-site":
            raise HTTPException(403, "Untrusted request origin.")


router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"], dependencies=[Depends(check_origin)])
cookie = APIKeyCookie(name=COOKIE_NAME, auto_error=False)


def get_db(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine, expire_on_commit=False) as session:
        yield session


Database = Annotated[Session, Depends(get_db)]
SessionCookie = Annotated[str | None, Depends(cookie)]


def session_info(user: User, expires: int) -> SessionInfo:
    return SessionInfo(
        id=user.id, email=user.email, display_name=user.display_name,
        role=user.role, workspaces=WORKSPACES[user.role], expires_at=expires,
    )


def require_session(request: Request, db: Database, token: SessionCookie) -> SessionInfo:
    denied = HTTPException(401, "Sign in to continue.")
    if not token:
        raise denied
    try:
        claims = decode_session(token, request.app.state.settings)
    except InvalidTokenError:
        raise denied from None
    user = db.scalar(
        select(User).join(AuthSession).where(
            AuthSession.id == claims["jti"],
            AuthSession.expires_at > datetime.now(UTC),
            User.password_hash.is_not(None),
        )
    )
    if not user or claims["sub"] != str(user.id):
        raise denied
    return session_info(user, claims["exp"])


CurrentUser = Annotated[SessionInfo, Depends(require_session)]


def start_session(request: Request, response: Response, db: Session, user: User) -> SessionInfo:
    settings = request.app.state.settings
    token, expires = issue_session(db, user, settings)
    db.commit()
    response.set_cookie(
        COOKIE_NAME, token, max_age=settings.session_minutes * 60,
        httponly=True, secure=settings.secure_cookie, samesite="lax", path="/",
    )
    return session_info(user, expires)


@router.post("/register", status_code=201)
def register(payload: Registration, request: Request, response: Response, db: Database) -> SessionInfo:
    conflict = HTTPException(409, "Unable to create an account with these details.")
    if db.scalar(select(User.id).where(func.lower(User.email) == payload.email)) is not None:
        raise conflict
    # Release SQLite read locks before hashing. The unique key handles concurrent inserts.
    db.rollback()
    user = User(
        display_name=payload.display_name,
        email=payload.email,
        password_hash=hash_password(payload.password.get_secret_value()),
        role=Role.ANALYST,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict from None
    return start_session(request, response, db, user)


@router.post("/login")
def login(payload: Credentials, request: Request, response: Response, db: Database) -> SessionInfo:
    attempts = request.app.state.login_attempts
    if not attempts.reserve(payload.email):
        raise HTTPException(429, "Too many sign-in attempts. Try again in five minutes.")
    user = db.scalar(select(User).where(User.email == payload.email))
    db.commit()  # End the read transaction before the expensive password verification.
    if not verify_password(payload.password.get_secret_value(), user.password_hash if user else None):
        raise HTTPException(401, "Incorrect email or password.")
    attempts.clear(payload.email)
    return start_session(request, response, db, user)


@router.get("/me")
def current_user(user: CurrentUser) -> SessionInfo:
    return user


@router.get("/access/{workspace}")
def workspace_access(workspace: str, user: CurrentUser) -> SessionInfo:
    if workspace not in user.workspaces:
        raise HTTPException(403, "This workspace requires a different role.")
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Database, token: SessionCookie) -> None:
    settings = request.app.state.settings
    if token:
        try:
            claims = decode_session(token, settings)
        except InvalidTokenError:
            pass
        else:
            db.execute(delete(AuthSession).where(AuthSession.id == claims["jti"]))
            db.commit()
    response.delete_cookie(COOKIE_NAME, path="/", secure=settings.secure_cookie, httponly=True, samesite="lax")
