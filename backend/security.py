from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .database import get_db
from .models import AuditLog, User

bearer = HTTPBearer(auto_error=False)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def hash_password(password: str, salt: str | None = None, iterations: int | None = None) -> tuple[str, str, int]:
    settings = get_settings()
    iterations = iterations or settings.password_iterations
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations)
    return digest.hex(), salt, iterations


def verify_password(password: str, expected_hash: str, salt: str) -> bool:
    actual, _, _ = hash_password(password, salt=salt)
    return hmac.compare_digest(actual, expected_hash)


def create_access_token(user: User, ttl_minutes: int | None = None) -> str:
    settings = get_settings()
    ttl = ttl_minutes or settings.token_ttl_minutes
    header = {"alg": "HS256", "typ": "SKYQUAKE"}
    payload = {
        "sub": user.id,
        "email": user.email,
        "role": user.role,
        "name": user.display_name,
        "iat": int(time.time()),
        "exp": int(time.time()) + ttl * 60,
    }
    body = _b64(json.dumps(header, separators=(",", ":")).encode()) + "." + _b64(
        json.dumps(payload, separators=(",", ":")).encode()
    )
    sig = hmac.new(settings.resolved_secret().encode(), body.encode(), hashlib.sha256).digest()
    return f"{body}.{_b64(sig)}"


def decode_access_token(token: str) -> dict:
    try:
        body, signature = token.rsplit(".", 1)
        expected = _b64(
            hmac.new(get_settings().resolved_secret().encode(), body.encode(), hashlib.sha256).digest()
        )
        if not hmac.compare_digest(signature, expected):
            raise ValueError("signature")
        payload = json.loads(_unb64(body.split(".")[1]))
        if int(payload["exp"]) < int(time.time()):
            raise ValueError("expired")
        return payload
    except Exception as exc:  # noqa: BLE001 - normalized auth error
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token") from exc


def optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> User | None:
    if not credentials:
        return None
    try:
        payload = decode_access_token(credentials.credentials)
    except HTTPException:
        # In bypass mode a stale/expired token must not lock the local user
        # out; the request simply falls back to the implicit administrator.
        if get_settings().auth_required:
            raise
        return None
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        if get_settings().auth_required:
            raise HTTPException(status_code=401, detail="User is inactive or missing")
        return None
    return user


def implicit_admin(db: Session) -> User:
    """Return the local administrator used when authentication is bypassed."""
    admin = db.scalar(
        select(User)
        .where(User.role == "administrator", User.is_active.is_(True))
        .order_by(User.id)
    )
    if admin:
        return admin
    # Fallback for an unseeded database: a transient identity with admin rights
    # so local development never blocks on a missing user row.
    return User(
        id=0,
        email="local-admin@skyquake.local",
        display_name="Local Administrator",
        role="administrator",
        is_active=True,
    )


def current_user(user: User | None = Depends(optional_user), db: Session = Depends(get_db)) -> User:
    if user:
        return user
    if not get_settings().auth_required:
        return implicit_admin(db)
    raise HTTPException(status_code=401, detail="Authentication required")


def require_roles(*roles: str):
    def dependency(user: User = Depends(current_user)) -> User:
        if user.role not in roles and user.role != "administrator":
            raise HTTPException(status_code=403, detail=f"Requires role: {', '.join(roles)}")
        return user

    return dependency


def write_access(user: User = Depends(current_user)) -> User:
    if user.role not in {"administrator", "researcher", "analyst"}:
        raise HTTPException(status_code=403, detail="Read-only role")
    return user


def audit(db: Session, user: User | None, action: str, resource: str, detail: dict | None = None) -> None:
    db.add(
        AuditLog(
            actor=user.email if user else "anonymous",
            action=action,
            resource=resource,
            detail=detail or {},
        )
    )


class FixedWindowLimiter:
    """Small in-process limiter. Production deployments should use a shared backend."""

    def __init__(self, limit: int = 120, window_seconds: int = 60):
        self.limit = limit
        self.window_seconds = window_seconds
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> bool:
        now = time.monotonic()
        bucket = self.hits[key]
        while bucket and bucket[0] < now - self.window_seconds:
            bucket.popleft()
        if len(bucket) >= self.limit:
            return False
        bucket.append(now)
        return True


write_limiter = FixedWindowLimiter(limit=80, window_seconds=60)


def enforce_write_rate(request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    if not write_limiter.check(client):
        raise HTTPException(status_code=429, detail="Too many write requests; retry shortly")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
