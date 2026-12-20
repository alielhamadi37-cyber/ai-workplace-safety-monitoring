"""Admin sign-in for the SiteGuard dashboard.

One operator account (ADMIN_USERNAME / ADMIN_PASSWORD in .env). A successful
login returns a signed token (HMAC-SHA256, standard library only) that the
web app keeps and sends back as ``Authorization: Bearer <token>``.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time
from functools import lru_cache

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, Field

from app.config import get_settings

router = APIRouter(prefix="/auth", tags=["Auth"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    expires_at: int


class CurrentUser(BaseModel):
    username: str
    expires_at: int


@lru_cache
def _secret_key() -> bytes:
    configured = get_settings().auth_secret_key
    return (configured or secrets.token_urlsafe(32)).encode("utf-8")


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(payload: str) -> str:
    return _b64encode(hmac.new(_secret_key(), payload.encode("ascii"), hashlib.sha256).digest())


def create_token(username: str, now: float | None = None) -> tuple[str, int]:
    issued = int(now if now is not None else time.time())
    expires_at = issued + int(get_settings().auth_token_hours * 3600)
    payload = _b64encode(json.dumps({"sub": username, "exp": expires_at}).encode("utf-8"))
    return f"{payload}.{_sign(payload)}", expires_at


def verify_token(token: str) -> CurrentUser:
    invalid = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Session expired, please sign in again.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload, signature = token.split(".", 1)
    except ValueError:
        raise invalid from None
    if not hmac.compare_digest(signature, _sign(payload)):
        raise invalid
    try:
        data = json.loads(_b64decode(payload))
        username, expires_at = str(data["sub"]), int(data["exp"])
    except (ValueError, KeyError, TypeError):
        raise invalid from None
    if expires_at <= time.time() or username != get_settings().admin_username:
        raise invalid
    return CurrentUser(username=username, expires_at=expires_at)


def get_current_user(authorization: str | None = Header(default=None)) -> CurrentUser:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign-in required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return verify_token(token.strip())


@router.post("/login", response_model=LoginResponse)
def login(credentials: LoginRequest) -> LoginResponse:
    settings = get_settings()
    username_ok = hmac.compare_digest(credentials.username.encode(), settings.admin_username.encode())
    password_ok = hmac.compare_digest(credentials.password.encode(), settings.admin_password.encode())
    if not (username_ok and password_ok):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password.")
    token, expires_at = create_token(settings.admin_username)
    return LoginResponse(access_token=token, username=settings.admin_username, expires_at=expires_at)


@router.get("/me", response_model=CurrentUser)
def me(authorization: str | None = Header(default=None)) -> CurrentUser:
    return get_current_user(authorization)
