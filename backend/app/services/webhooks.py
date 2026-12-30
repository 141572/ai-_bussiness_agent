"""Outgoing webhooks: event outbox, HMAC signing, delivery with exponential backoff, demo receiver."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import random
import time
from datetime import timedelta
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import NotFoundError, ValidationFailed
from app.models import (
    AppSetting,
    DemoWebhookReceipt,
    WebhookDelivery,
    WebhookEndpoint,
    WebhookEvent,
    ensure_aware,
    utcnow,
)
from app.services.audit import record_audit

log = logging.getLogger("webhooks")

EVENT_TYPES = ["order.created", "handoff.created", "handoff.resolved", "notification.sent", "webhook.test"]
DEMO_FAIL_KEY = "demo_receiver_fail_mode"


# ----------------------------------------------------------------- signing
def build_body(event: WebhookEvent) -> bytes:
    payload = {
        "event_id": event.id,
        "event_type": event.event_type,
        "occurred_at": ensure_aware(event.occurred_at).isoformat().replace("+00:00", "Z"),
        "data": event.payload,
    }
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()


def sign(body: bytes, timestamp: int, secret: Optional[str] = None) -> str:
    secret = secret or get_settings().webhook_signing_secret
    mac = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
    return f"v1={mac}"


def verify_signature(body: bytes, timestamp_header: str, signature_header: str, now: Optional[float] = None) -> tuple[bool, str]:
    """Verify HMAC and reject stale timestamps (replay protection)."""
    s = get_settings()
    try:
        ts = int(timestamp_header)
    except (TypeError, ValueError):
        return False, "invalid_timestamp"
    now = now if now is not None else time.time()
    if abs(now - ts) > s.webhook_replay_window_seconds:
        return False, "timestamp_out_of_window"
    expected = sign(body, ts)
    if not hmac.compare_digest(expected, signature_header or ""):
        return False, "bad_signature"
    return True, "ok"


# ----------------------------------------------------------------- endpoints
def validate_endpoint_url(url: str) -> str:
    s = get_settings()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValidationFailed("URL webhook tidak valid.", code="INVALID_WEBHOOK_URL")
    if s.environment == "production" and parsed.scheme != "https" and url != s.demo_webhook_url:
        raise ValidationFailed("Webhook wajib menggunakan HTTPS di production.", code="WEBHOOK_HTTPS_REQUIRED")
    return url


def validate_event_types(types: list[str]) -> list[str]:
    bad = [t for t in types if t not in EVENT_TYPES]
    if bad:
        raise ValidationFailed(f"Event type tidak dikenal: {', '.join(bad)}", code="INVALID_EVENT_TYPE")
    return types


# ----------------------------------------------------------------- outbox
def emit_event(db: Session, event_type: str, data: dict[str, Any], only_endpoint_id: Optional[str] = None) -> WebhookEvent:
    """Persist event + one delivery per subscribed endpoint (transactional outbox)."""
    event = WebhookEvent(event_type=event_type, payload=data)
    db.add(event)
    db.flush()
    q = select(WebhookEndpoint).where(WebhookEndpoint.is_active.is_(True))
    if only_endpoint_id:
        q = select(WebhookEndpoint).where(WebhookEndpoint.id == only_endpoint_id)
    for ep in db.execute(q).scalars():
        if only_endpoint_id or not ep.event_types or event_type in ep.event_types:
            db.add(WebhookDelivery(event_id=event.id, endpoint_id=ep.id, status="pending", next_attempt_at=utcnow()))
    db.flush()
    return event


def backoff_seconds(attempts: int) -> float:
    base = get_settings().webhook_backoff_base_seconds
    return base * (2 ** max(attempts - 1, 0)) + random.uniform(0, base / 2)


def deliver(db: Session, delivery: WebhookDelivery, client: Optional[httpx.Client] = None) -> WebhookDelivery:
    s = get_settings()
    event, endpoint = delivery.event, delivery.endpoint
    body = build_body(event)
    ts = int(time.time())
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "ai-agent-webhooks/1.0",
        "X-Webhook-Id": event.id,
        "X-Webhook-Event": event.event_type,
        "X-Webhook-Timestamp": str(ts),
        "X-Webhook-Signature": sign(body, ts),
    }
    delivery.attempts += 1
    delivery.last_attempt_at = utcnow()
    ok, code, err = False, None, None
    own_client = client is None
    client = client or httpx.Client(timeout=s.webhook_timeout_seconds)
    try:
        resp = client.post(endpoint.url, content=body, headers=headers)
        code = resp.status_code
        ok = 200 <= code < 300
        if not ok:
            err = f"HTTP {code}"
    except httpx.HTTPError as exc:
        err = f"{type(exc).__name__}: {exc}"[:500]
    finally:
        if own_client:
            client.close()

    delivery.last_status_code = code
    delivery.last_error = err
    if ok:
        delivery.status = "success"
        delivery.next_attempt_at = None
    elif delivery.attempts >= s.webhook_max_attempts:
        delivery.status = "dead"  # dead-letter: requires manual replay
        delivery.next_attempt_at = None
    else:
        delivery.status = "retrying"
        delivery.next_attempt_at = utcnow() + timedelta(seconds=backoff_seconds(delivery.attempts))
    record_audit(
        db, "system:webhook-dispatcher", "webhook.delivery", "success" if ok else "failure", delivery.id,
        {"event_id": event.id, "event_type": event.event_type, "attempt": delivery.attempts, "status_code": code, "error": err, "delivery_status": delivery.status},
    )
    db.flush()
    return delivery


def process_due_deliveries(db: Session, limit: int = 20, client: Optional[httpx.Client] = None) -> int:
    now = utcnow()
    q = (
        select(WebhookDelivery)
        .where(WebhookDelivery.status.in_(["pending", "retrying"]), WebhookDelivery.next_attempt_at <= now)
        .order_by(WebhookDelivery.next_attempt_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    due = list(db.execute(q).scalars())
    for d in due:
        deliver(db, d, client=client)
        db.commit()
    return len(due)


def replay_delivery(db: Session, delivery_id: str, actor: str) -> WebhookDelivery:
    d = db.get(WebhookDelivery, delivery_id)
    if d is None:
        raise NotFoundError("Delivery tidak ditemukan.", code="DELIVERY_NOT_FOUND")
    d.status = "pending"
    d.next_attempt_at = utcnow()
    d.attempts = 0
    record_audit(db, actor, "webhook.replay", "success", d.id, {"event_id": d.event_id})
    db.flush()
    return d


def delivery_to_dict(d: WebhookDelivery) -> dict:
    iso = lambda v: ensure_aware(v).isoformat() if v else None  # noqa: E731
    return {
        "id": d.id,
        "event_id": d.event_id,
        "event_type": d.event.event_type if d.event else None,
        "endpoint_id": d.endpoint_id,
        "endpoint_url": d.endpoint.url if d.endpoint else None,
        "status": d.status,
        "attempts": d.attempts,
        "last_status_code": d.last_status_code,
        "last_error": d.last_error,
        "last_attempt_at": iso(d.last_attempt_at),
        "next_attempt_at": iso(d.next_attempt_at),
        "created_at": iso(d.created_at),
    }


# ----------------------------------------------------------------- demo receiver
def get_demo_fail_mode(db: Session) -> bool:
    row = db.get(AppSetting, DEMO_FAIL_KEY)
    return bool(row and row.value == "1")


def set_demo_fail_mode(db: Session, enabled: bool) -> None:
    row = db.get(AppSetting, DEMO_FAIL_KEY)
    if row is None:
        db.add(AppSetting(key=DEMO_FAIL_KEY, value="1" if enabled else "0"))
    else:
        row.value = "1" if enabled else "0"
    db.flush()


def receive_demo(db: Session, body: bytes, ts: str, signature: str) -> tuple[int, dict]:
    valid, reason = verify_signature(body, ts, signature)
    try:
        payload = json.loads(body or b"{}")
    except json.JSONDecodeError:
        payload = {}
    if not valid:
        return 401, {"accepted": False, "reason": reason}
    if get_demo_fail_mode(db):
        return 503, {"accepted": False, "reason": "simulated_failure"}
    db.add(
        DemoWebhookReceipt(
            event_id=str(payload.get("event_id", "")),
            event_type=str(payload.get("event_type", "")),
            signature_valid=True,
            payload=payload,
        )
    )
    db.flush()
    return 200, {"accepted": True}
