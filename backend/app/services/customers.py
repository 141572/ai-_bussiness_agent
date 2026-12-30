"""Customer data access with per-resource authorization and data minimisation."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.errors import ForbiddenError, NotFoundError
from app.models import Customer
from app.redaction import mask_email
from app.security import Principal


def authorize_customer_access(principal: Principal, customer_id: str) -> None:
    if principal.is_staff:
        return
    if principal.customer_id is None or principal.customer_id != customer_id:
        raise ForbiddenError("Anda hanya dapat mengakses data akun Anda sendiri.", code="CUSTOMER_ACCESS_DENIED")


def customer_profile(db: Session, principal: Principal, customer_id: str) -> dict:
    authorize_customer_access(principal, customer_id)
    c = db.get(Customer, customer_id)
    if c is None:
        raise NotFoundError("Data pelanggan tidak ditemukan.", code="CUSTOMER_NOT_FOUND")
    return {
        "id": c.id,
        "display_name": c.name,
        "account_status": c.account_status,
        "email_masked": mask_email(c.email),
        "phone_masked": c.phone_masked,
        "member_since": c.created_at.date().isoformat() if c.created_at else None,
    }
