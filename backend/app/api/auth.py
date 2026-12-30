"""Authentication & demo-account endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import User
from app.rate_limit import rate_limit_api
from app.security import Principal, create_access_token, get_current_principal, verify_password
from app.services.audit import record_audit

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(rate_limit_api)])

DEMO_ACCOUNTS = [
    {"email": "budi@demo.id", "password": "demo1234", "role": "customer", "label": "Pelanggan Demo (Budi — pemilik ORD-10025)"},
    {"email": "siti@demo.id", "password": "demo1234", "role": "customer", "label": "Pelanggan Lain (Siti — uji akses silang ORD-10026)"},
    {"email": "cs@demo.id", "password": "demo1234", "role": "operator", "label": "Customer Service / Operator"},
    {"email": "admin@demo.id", "password": "demo1234", "role": "admin", "label": "Admin Bisnis & Integrasi"},
]


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: EmailStr
    password: str = Field(..., min_length=4, max_length=128)


@router.post("/login")
def login(body: LoginRequest, db: Session = Depends(get_db)) -> dict:
    user = db.execute(select(User).where(User.email == body.email.lower())).scalar_one_or_none()
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        record_audit(db, f"anon:{body.email.lower()}", "auth.login", "denied", None, {})
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Email atau kata sandi tidak sesuai."},
        )
    token = create_access_token(user)
    record_audit(db, f"{user.role}:{user.id}", "auth.login", "success", user.id, {})
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "role": user.role,
            "display_name": user.display_name,
            "customer_id": user.customer_id,
        },
    }


@router.get("/me")
def me(p: Principal = Depends(get_current_principal)) -> dict:
    return {
        "id": p.user_id,
        "email": p.email,
        "role": p.role,
        "display_name": p.display_name,
        "customer_id": p.customer_id,
    }


@router.get("/demo-accounts")
def demo_accounts() -> list[dict]:
    if not get_settings().demo_mode:
        return []
    return DEMO_ACCOUNTS
