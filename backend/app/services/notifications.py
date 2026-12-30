"""Customer notifications (simulated channel) — idempotent per (template, event)."""
from __future__ import annotations

import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import NotFoundError, ValidationFailed
from app.models import Customer, Notification
from app.redaction import mask_email
from app.services.audit import record_audit
from app.services.webhooks import emit_event

TEMPLATES = {
    "order_created": "Konfirmasi pesanan dibuat",
    "order_status_update": "Pembaruan status pesanan",
    "handoff_created": "Tiket customer service dibuat",
}


def send_notification(db: Session, *, actor: str, customer_id: str, template: str, event_id: str, channel: str = "email") -> tuple[dict, bool]:
    if template not in TEMPLATES:
        raise ValidationFailed(f"Template notifikasi tidak dikenal: {template}", code="UNKNOWN_TEMPLATE")
    if not event_id or len(event_id) > 80:
        raise ValidationFailed("event_id wajib diisi.", code="INVALID_EVENT_ID")
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise NotFoundError("Penerima tidak ditemukan.", code="CUSTOMER_NOT_FOUND")

    key = f"{customer_id}:{template}:{event_id}"
    existing = db.execute(select(Notification).where(Notification.idempotency_key == key)).scalar_one_or_none()
    if existing:
        return _to_dict(existing, customer), False

    ref = "NTF-" + hashlib.sha256(key.encode()).hexdigest()[:10].upper()
    n = Notification(
        recipient_customer_id=customer_id, channel=channel, template=template,
        event_id=event_id, idempotency_key=key, status="sent", reference=ref,
    )
    db.add(n)
    db.flush()
    record_audit(db, actor, "notification.send", "success", n.id, {"template": template, "event_id": event_id, "channel": channel})
    emit_event(db, "notification.sent", {"notification_id": n.id, "template": template, "reference": ref, "related_event_id": event_id})
    return _to_dict(n, customer), True


def _to_dict(n: Notification, customer: Customer) -> dict:
    return {
        "delivery_status": n.status,
        "reference": n.reference,
        "channel": n.channel,
        "recipient": mask_email(customer.email),
        "template": n.template,
    }
