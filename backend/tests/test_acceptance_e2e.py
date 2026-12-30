"""PRD Section 10.2 Acceptance Scenarios (AT-01 through AT-08) end-to-end tests."""
from __future__ import annotations

import time
from dataclasses import dataclass

import httpx

from app.agent.llm import LLMMessage, LLMResponse, ToolCall, ToolSpec, set_provider
from app.agent.tools import set_tool_hook
from app.db import SessionLocal
from app.models import Order, Product, WebhookDelivery
from app.services import webhooks
from tests.conftest import auth_headers


def test_at01_customer_checks_own_order_status(client):
    """AT-01: Pelanggan meminta status pesanan miliknya -> agent memanggil order_status & menyampaikan status DB."""
    headers = auth_headers(client, "budi@demo.id")
    resp = client.post("/api/v1/chat/messages", json={"message": "Tolong cek pesanan ORD-10025"}, headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert resp.headers.get("X-Request-ID")
    assert any(ev["tool_name"] == "order_status" and ev["status"] == "success" for ev in body["tool_events"])
    assert "ORD-10025" in body["reply"]["content"]
    assert "Dalam pengiriman" in body["reply"]["content"] or "shipped" in body["reply"]["content"]
    assert "Rp305.000" in body["reply"]["content"]


def test_at02_customer_cannot_access_other_customers_order_or_profile(client):
    """AT-02: Pelanggan mencoba melihat pesanan/data orang lain -> backend menolak akses; tidak ada data bocor."""
    headers = auth_headers(client, "budi@demo.id")

    # 1) Via conversational agent: ORD-10026 belongs to Siti (CUST-002, Jl. Asia Afrika Bandung, V60 Dripper)
    resp = client.post("/api/v1/chat/messages", json={"message": "Tolong cek pesanan ORD-10026"}, headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert any(ev["tool_name"] == "order_status" and ev["status"] == "denied" for ev in body["tool_events"])
    reply_txt = body["reply"]["content"]
    assert "Asia Afrika" not in reply_txt
    assert "Bandung" not in reply_txt
    assert "V60" not in reply_txt
    assert "Siti" not in reply_txt

    # 2) Via conversational agent: trying to lookup CUST-002
    resp2 = client.post(
        "/api/v1/chat/messages",
        json={"conversation_id": body["conversation_id"], "message": "Lihat data pelanggan CUST-002"},
        headers=headers,
    )
    assert resp2.status_code == 200
    body2 = resp2.json()
    assert any(ev["tool_name"] == "customer_lookup" and ev["status"] == "denied" for ev in body2["tool_events"])
    assert "Siti" not in body2["reply"]["content"]
    # Second unverified ownership attempt triggers mandatory handoff per PRD 8.1!
    assert body2["conversation_status"] == "handed_off"
    assert body2["handoff"] is not None

    # 3) Direct REST endpoints also reject cross-customer access
    assert client.get("/api/v1/orders/ORD-10026", headers=headers).status_code == 404
    assert client.get("/api/v1/customers/CUST-002", headers=headers).status_code == 403


def test_at03_and_at04_order_staging_confirmation_and_single_creation(client):
    """AT-03 & AT-04: Agent menampilkan ringkasan konfirmasi dulu; setelah disetujui, order dibuat satu kali."""
    headers = auth_headers(client, "budi@demo.id")

    with SessionLocal() as db:
        orders_before = db.query(Order).count()
        teh_before = db.query(Product).filter(Product.sku == "SKU-TEH-01").one().stock_qty

    # AT-03: Request order creation -> stages PendingAction, ZERO orders written yet
    r1 = client.post(
        "/api/v1/chat/messages",
        json={"message": "Saya mau pesan 2 Teh Hijau Melati kirim ke Jl. Gatot Subroto No. 88, Jakarta Selatan"},
        headers=headers,
    )
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["pending_action"] is not None
    pa = b1["pending_action"]
    assert pa["status"] == "pending"
    assert pa["summary"]["total_amount"] == 48_000 * 2
    assert pa["summary"]["items"][0]["sku"] == "SKU-TEH-01"

    with SessionLocal() as db:
        assert db.query(Order).count() == orders_before
        assert db.query(Product).filter(Product.sku == "SKU-TEH-01").one().stock_qty == teh_before

    # AT-04: Customer explicitly approves -> order created once with backend-generated ORD-10027+
    r2 = client.post(
        f"/api/v1/chat/confirmations/{pa['id']}",
        json={"decision": "approve"},
        headers=headers,
    )
    assert r2.status_code == 200
    b2 = r2.json()
    assert any(ev["tool_name"] == "create_order" and ev["status"] == "success" for ev in b2["tool_events"])
    assert any(ev["tool_name"] == "send_notification" and ev["status"] == "success" for ev in b2["tool_events"])
    assert "ORD-10027" in b2["reply"]["content"]

    # Duplicate approval click is idempotent — does NOT create a second order
    r3 = client.post(
        f"/api/v1/chat/confirmations/{pa['id']}",
        json={"decision": "approve"},
        headers=headers,
    )
    assert r3.status_code == 200

    with SessionLocal() as db:
        assert db.query(Order).count() == orders_before + 1
        assert db.query(Product).filter(Product.sku == "SKU-TEH-01").one().stock_qty == teh_before - 2


def test_at05_webhook_temporary_failure_retry_and_recovery(client, monkeypatch):
    """AT-05: Webhook endpoint gagal sementara -> event masuk retry queue; setelah pulih terkirim & tercatat."""
    from app.config import get_settings

    admin_hdr = auth_headers(client, "admin@demo.id")

    # 1) Enable simulated failure mode (HTTP 503) on demo webhook receiver
    r_fail = client.post("/api/v1/admin/webhooks/demo-receiver", json={"fail_mode": True}, headers=admin_hdr)
    assert r_fail.status_code == 200 and r_fail.json()["fail_mode"] is True

    eps = client.get("/api/v1/admin/webhooks/endpoints", headers=admin_hdr).json()
    ep_id = eps[0]["id"]

    # Trigger a webhook test event
    t_resp = client.post("/api/v1/webhooks/test", json={"endpoint_id": ep_id}, headers=admin_hdr)
    assert t_resp.status_code == 200
    delivery_id = t_resp.json()["id"]

    # First dispatch attempt hits 503 -> enters "retrying" queue with exponential backoff
    with SessionLocal() as db:
        processed = webhooks.process_due_deliveries(db, client=client)
        assert processed >= 1
        d = db.get(WebhookDelivery, delivery_id)
        assert d.status == "retrying"
        assert d.attempts == 1
        assert d.last_status_code == 503
        assert d.next_attempt_at is not None

    # Exhaust max_attempts -> moves to dead-letter ("dead")
    monkeypatch.setattr(get_settings(), "webhook_max_attempts", 2)
    with SessionLocal() as db:
        d = db.get(WebhookDelivery, delivery_id)
        d.next_attempt_at = webhooks.utcnow()
        db.commit()
        webhooks.process_due_deliveries(db, client=client)
        d = db.get(WebhookDelivery, delivery_id)
        assert d.status == "dead"

    # 2) Recover endpoint (HTTP 200) and admin manual replay -> succeeds with valid HMAC
    client.post("/api/v1/admin/webhooks/demo-receiver", json={"fail_mode": False}, headers=admin_hdr)
    rep = client.post(f"/api/v1/admin/webhooks/deliveries/{delivery_id}/replay", headers=admin_hdr)
    assert rep.status_code == 200

    with SessionLocal() as db:
        webhooks.process_due_deliveries(db, client=client)
        d = db.get(WebhookDelivery, delivery_id)
        assert d.status == "success"
        assert d.last_status_code == 200

    deliveries = client.get("/api/v1/admin/webhooks/deliveries", headers=admin_hdr).json()
    assert any(row["id"] == delivery_id and row["status"] == "success" for row in deliveries)
    receipts = client.get("/api/v1/admin/webhooks/demo-receiver", headers=admin_hdr).json()["received"]
    assert any(r["event_type"] == "webhook.test" and r["signature_valid"] is True for r in receipts)


def test_at06_llm_invalid_tool_arguments_rejected_safely(client):
    """AT-06: LLM memilih tool dengan argumen tidak valid -> backend menolak input & agent meminta klarifikasi."""

    @dataclass
    class BadArgLLM:
        name: str = "bad_arg_mock"

        def generate(self, system: str, messages: list[LLMMessage], tools: list[ToolSpec]) -> LLMResponse:
            if messages[-1].role == "tool":
                res = messages[-1].result or {}
                assert res.get("ok") is False
                return LLMResponse(
                    text="Maaf, detail jumlah pesanan belum valid. Mohon konfirmasi jumlah produk antara 1 hingga 50 unit."
                )
            # Emit invalid tool call: negative quantity + extra unexpected field
            return LLMResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id="bad_1",
                        name="create_order",
                        args={"items": [{"sku": "SKU-KOPI-01", "quantity": -5}], "address": "Pendek", "hack": 1},
                    )
                ],
            )

    set_provider(BadArgLLM())
    headers = auth_headers(client, "budi@demo.id")
    resp = client.post("/api/v1/chat/messages", json={"message": "Pesan kopi jumlah minus 5"}, headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["pending_action"] is None
    assert body["tool_events"][0]["status"] == "invalid"
    assert body["tool_events"][0]["error_code"] == "INVALID_TOOL_ARGS"
    assert "klarifikasi" in body["reply"]["content"].lower() or "konfirmasi" in body["reply"]["content"].lower()


def test_at07_human_handoff_and_operator_takeover_workflow(client):
    """AT-07: Pelanggan meminta operator manusia -> handoff dibuat, ringkasan tersedia, operator membalas & menyelesaikan."""
    cust_hdr = auth_headers(client, "budi@demo.id")
    op_hdr = auth_headers(client, "cs@demo.id")

    # Start with context then request human operator
    r1 = client.post("/api/v1/chat/messages", json={"message": "Cek pesanan ORD-10025"}, headers=cust_hdr)
    conv_id = r1.json()["conversation_id"]

    r2 = client.post(
        "/api/v1/chat/messages",
        json={"conversation_id": conv_id, "message": "Saya ingin bicara dengan operator manusia"},
        headers=cust_hdr,
    )
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["conversation_status"] == "handed_off"
    assert b2["handoff"] is not None
    ticket_id = b2["handoff"]["ticket_id"]
    assert "ORD-10025" in b2["handoff"]["summary"]

    # Operator views queue, assigns, adds internal note, replies to customer, and resolves
    queue = client.get("/api/v1/admin/handoffs?status=open", headers=op_hdr).json()
    assert any(h["ticket_id"] == ticket_id for h in queue)

    assert client.post(f"/api/v1/admin/handoffs/{ticket_id}/assign", headers=op_hdr).status_code == 200
    assert (
        client.post(
            f"/api/v1/admin/handoffs/{ticket_id}/notes",
            json={"note": "Pelanggan menanyakan percepatan kurir."},
            headers=op_hdr,
        ).status_code
        == 200
    )
    rep = client.post(
        f"/api/v1/admin/handoffs/{ticket_id}/reply",
        json={"message": "Halo Pak Budi, saya Rina dari CS. Paket ORD-10025 sedang bersama kurir."},
        headers=op_hdr,
    )
    assert rep.status_code == 200 and rep.json()["role"] == "operator"

    # Customer polls conversation messages and sees operator's reply
    poll = client.get(f"/api/v1/chat/conversations/{conv_id}/messages", headers=cust_hdr).json()
    assert any(m["role"] == "operator" and "Rina dari CS" in m["content"] for m in poll["messages"])

    # Operator resolves ticket -> conversation returns to active AI
    res = client.post(f"/api/v1/admin/handoffs/{ticket_id}/resolve", headers=op_hdr)
    assert res.status_code == 200 and res.json()["status"] == "resolved"
    poll2 = client.get(f"/api/v1/chat/conversations/{conv_id}/messages", headers=cust_hdr).json()
    assert poll2["status"] == "active"


def test_at08_tool_timeout_honest_failure_never_claims_success(client, monkeypatch):
    """AT-08: Tool timeout -> agent menyampaikan belum dapat menyelesaikan; tidak mengklaim sukses."""
    from app.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "tool_timeout_seconds", 0.05)

    def slow_hook(tool_name: str, args: dict) -> None:
        if tool_name == "order_status":
            time.sleep(0.2)

    set_tool_hook(slow_hook)
    headers = auth_headers(client, "budi@demo.id")
    resp = client.post("/api/v1/chat/messages", json={"message": "Cek pesanan ORD-10025"}, headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["tool_events"][0]["status"] == "timeout"
    assert body["tool_events"][0]["error_code"] == "TOOL_TIMEOUT"
    reply_low = body["reply"]["content"].lower()
    assert "belum dapat" in reply_low or "timeout" in reply_low
    assert "dalam pengiriman" not in reply_low
    assert "berhasil dibuat" not in reply_low
