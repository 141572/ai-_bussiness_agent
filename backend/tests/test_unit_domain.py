"""Unit tests: schema validation, pricing/stock rules, authorization, idempotency, redaction & HMAC."""
from __future__ import annotations

import time

import pytest
from pydantic import ValidationError

from app.agent.tools import CreateOrderArgs, OrderStatusArgs
from app.db import SessionLocal
from app.errors import ForbiddenError, ValidationFailed
from app.models import Product
from app.redaction import mask_email, redact, redact_text
from app.security import Principal
from app.services import customers, notifications, orders, webhooks


def test_tool_schema_strict_forbids_extra_and_bad_qty():
    with pytest.raises(ValidationError):
        CreateOrderArgs.model_validate(
            {
                "items": [{"sku": "SKU-KOPI-01", "quantity": 1}],
                "address": "Jl. Merdeka No. 10, Jakarta Pusat",
                "injected_admin_flag": True,
            }
        )
    with pytest.raises(ValidationError):
        CreateOrderArgs.model_validate(
            {"items": [{"sku": "SKU-KOPI-01", "quantity": 0}], "address": "Jl. Merdeka No. 10, Jakarta Pusat"}
        )
    assert OrderStatusArgs.model_validate({"order_id": "  ORD-10025 "}).order_id == "ORD-10025"


def test_quote_and_idempotent_order_creation(client):
    with SessionLocal() as db:
        kopi = db.query(Product).filter(Product.sku == "SKU-KOPI-01").one()
        initial_stock = kopi.stock_qty

        # Backend ignores any client-fabricated price and computes authoritative DB price (85_000 * 3)
        quote = orders.quote_order(
            db,
            [{"sku": "SKU-KOPI-01", "quantity": 1}, {"sku": "sku-kopi-01", "quantity": 2}],
            "Jl. Kebon Sirih No. 21, Jakarta Pusat",
        )
        assert quote["total_amount"] == 85_000 * 3
        assert quote["items"][0]["quantity"] == 3

        # Insufficient stock rejected
        with pytest.raises(ValidationFailed) as exc:
            orders.quote_order(db, [{"sku": "SKU-DRIP-01", "quantity": 45}], "Jl. Kebon Sirih No. 21, Jakarta Pusat")
        assert exc.value.code == "INSUFFICIENT_STOCK"

        # Short address rejected
        with pytest.raises(ValidationFailed) as exc2:
            orders.quote_order(db, [{"sku": "SKU-KOPI-01", "quantity": 1}], "Jakarta")
        assert exc2.value.code == "INVALID_ADDRESS"

        # Idempotent order write deducts stock ONCE across duplicate retries
        order1, created1 = orders.create_order(
            db,
            actor="customer:usr_budi",
            customer_id="CUST-001",
            items=[{"sku": "SKU-KOPI-01", "quantity": 2}],
            address="Jl. Kebon Sirih No. 21, Jakarta Pusat",
            idempotency_key="idem-unit-001",
            source="api",
        )
        db.commit()
        assert created1 is True

        order2, created2 = orders.create_order(
            db,
            actor="customer:usr_budi",
            customer_id="CUST-001",
            items=[{"sku": "SKU-KOPI-01", "quantity": 2}],
            address="Jl. Kebon Sirih No. 21, Jakarta Pusat",
            idempotency_key="idem-unit-001",
            source="api",
        )
        assert created2 is False
        assert order2.id == order1.id
        db.refresh(kopi)
        assert kopi.stock_qty == initial_stock - 2


def test_authorization_and_notification_idempotency(client):
    budi = Principal("usr_budi", "budi@demo.id", "customer", "Budi", "CUST-001")
    admin = Principal("usr_admin", "admin@demo.id", "admin", "Admin", None)
    with SessionLocal() as db:
        prof = customers.customer_profile(db, budi, "CUST-001")
        assert prof["email_masked"] == "b***@demo.id"
        with pytest.raises(ForbiddenError):
            customers.customer_profile(db, budi, "CUST-002")
        # Staff is authorized
        assert customers.customer_profile(db, admin, "CUST-002")["id"] == "CUST-002"

        # Notification idempotency
        n1, c1 = notifications.send_notification(
            db, actor=budi.actor, customer_id="CUST-001", template="order_status_update", event_id="ORD-10025"
        )
        n2, c2 = notifications.send_notification(
            db, actor=budi.actor, customer_id="CUST-001", template="order_status_update", event_id="ORD-10025"
        )
        assert c1 is True and c2 is False
        assert n1["reference"] == n2["reference"]


def test_pii_and_secret_redaction():
    assert mask_email("budi.santoso@example.co.id") == "b***********@example.co.id"
    txt = redact_text("Hubungi saya di budi@demo.id atau +6281234567890, kartu 4111 2222 3333 4444.")
    assert "budi@demo.id" not in txt
    assert "81234567" not in txt
    assert "4111 2222" not in txt
    cleaned = redact({"api_key": "super-secret", "token": "jwt-value", "nested": {"email": "siti@demo.id"}})
    assert cleaned["api_key"] == "[REDACTED]"
    assert cleaned["token"] == "[REDACTED]"
    assert "siti@demo.id" not in cleaned["nested"]["email"]


def test_webhook_hmac_signature_and_replay_protection(client):
    body = b'{"event_id":"evt_1","event_type":"order.created"}'
    now = int(time.time())
    sig = webhooks.sign(body, now)
    assert webhooks.verify_signature(body, str(now), sig, now=now) == (True, "ok")
    # Tampered payload fails
    assert webhooks.verify_signature(body + b" ", str(now), sig, now=now) == (False, "bad_signature")
    # Replay attack outside 300s window fails even with valid HMAC for that old timestamp
    old_ts = now - 600
    old_sig = webhooks.sign(body, old_ts)
    assert webhooks.verify_signature(body, str(old_ts), old_sig, now=now) == (False, "timestamp_out_of_window")
