"""Authentication (JWT bearer) and role-based authorization."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import User, utcnow

_PBKDF2_ITER = 200_000
bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _PBKDF2_ITER)
    return f"pbkdf2_sha256${_PBKDF2_ITER}${salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt, digest = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iters))
        return hmac.compare_digest(dk.hex(), digest)
    except Exception:
        return False


def create_access_token(user: User) -> str:
    s = get_settings()
    now = utcnow()
    payload = {
        "sub": user.id,
        "role": user.role,
        "cid": user.customer_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=s.access_token_ttl_minutes)).timestamp()),
    }
    return jwt.encode(payload, s.app_secret, algorithm="HS256")


@dataclass(frozen=True)
class Principal:
    """The authenticated actor. customer_id comes from the verified token — never from chat text."""

    user_id: str
    email: str
    role: str
    display_name: str
    customer_id: Optional[str]

    @property
    def actor(self) -> str:
        return f"{self.role}:{self.user_id}"

    @property
    def is_staff(self) -> bool:
        return self.role in ("admin", "operator")


def _unauthorized(msg: str = "Sesi tidak valid atau kedaluwarsa.") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": "UNAUTHORIZED", "message": msg},
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_principal(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> Principal:
    if creds is None or creds.scheme.lower() != "bearer":
        raise _unauthorized("Autentikasi diperlukan.")
    try:
        payload = jwt.decode(creds.credentials, get_settings().app_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise _unauthorized()
    user = db.get(User, payload.get("sub"))
    if user is None or not user.is_active:
        raise _unauthorized()
    return Principal(user.id, user.email, user.role, user.display_name, user.customer_id)


def require_roles(*roles: str):
    def dep(p: Principal = Depends(get_current_principal)) -> Principal:
        if p.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "FORBIDDEN", "message": "Anda tidak memiliki akses ke sumber daya ini."},
            )
        return p

    return dep


require_customer = require_roles("customer")
require_admin = require_roles("admin")
require_staff = require_roles("admin", "operator")
