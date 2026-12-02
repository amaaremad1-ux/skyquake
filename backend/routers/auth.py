from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..config import get_settings
from ..models import User
from ..schemas import LoginRequest, UserCreate
from ..security import (
    audit,
    create_access_token,
    current_user,
    enforce_write_rate,
    hash_password,
    require_roles,
    verify_password,
)
from ..serializers import row_dict

router = APIRouter(prefix="/auth", tags=["authentication"])

ROLES = ["administrator", "researcher", "analyst", "reviewer", "viewer"]


def _public_user(user: User) -> dict:
    data = row_dict(user)
    data.pop("password_hash", None)
    data.pop("password_salt", None)
    return data


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    enforce_write_rate(request)
    user = db.scalar(select(User).where(User.email == payload.email.strip().lower()))
    if not user or not user.password_hash or not user.password_salt:
        audit(db, None, "auth.login_failed", payload.email[:120], {"reason": "unknown account"})
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not verify_password(payload.password, user.password_hash, user.password_salt):
        audit(db, None, "auth.login_failed", user.email, {"reason": "wrong password"})
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is inactive")
    token = create_access_token(user)
    audit(db, user, "auth.login", user.email, {"role": user.role})
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": 720,
        "user": _public_user(user),
        "notice": "Local development authentication. Replace the signing secret and password store before production use.",
    }


@router.post("/demo")
def demo_login(request: Request, db: Session = Depends(get_db)) -> dict:
    """Issue a short-lived viewer token for the local demonstration."""
    enforce_write_rate(request)
    user = db.scalar(select(User).where(User.email == "demo@skyquake.local"))
    if not user:
        user = User(
            email="demo@skyquake.local",
            display_name="Demo Viewer",
            role="viewer",
            is_active=True,
        )
        db.add(user)
        db.flush()
    token = create_access_token(user, ttl_minutes=60)
    audit(db, user, "auth.demo_session", "demo", {"ttl_minutes": 60})
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": 60,
        "user": _public_user(user),
        "notice": "Short-lived demo viewer token. Read-only role; some actions require a researcher or administrator account.",
    }


@router.get("/me")
def me(user: User = Depends(current_user)) -> dict:
    settings = get_settings()
    return {
        "user": _public_user(user),
        "roles": ROLES,
        "auth_required": settings.auth_required,
        "auth_mode": "required" if settings.auth_required else "bypass",
    }


@router.get("/users")
def list_users(db: Session = Depends(get_db), _: User = Depends(require_roles("administrator"))) -> dict:
    users = db.scalars(select(User).order_by(User.id)).all()
    return {"items": [_public_user(user) for user in users], "total": len(users)}


@router.post("/users", status_code=201)
def create_user(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("administrator")),
) -> dict:
    enforce_write_rate(request)
    email = payload.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="A user with this email already exists")
    digest, salt, _ = hash_password(payload.password)
    user = User(
        email=email,
        display_name=payload.display_name,
        role=payload.role,
        password_hash=digest,
        password_salt=salt,
        is_active=True,
    )
    db.add(user)
    db.flush()
    audit(db, admin, "auth.user_created", email, {"role": payload.role})
    db.commit()
    return {"user": _public_user(user), "created_at": datetime.now(timezone.utc).isoformat()}
