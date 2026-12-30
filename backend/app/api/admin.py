"""Admin & operator console endpoints: metrics, handoffs, conversations, audit, webhooks, catalog."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.agent import orchestrator
from app.api.chat import _kick_webhooks_async
from app.db import get_db
from app.errors import ConflictError, NotFoundError
from app.models import (
    AuditLog,
    Conversation,
    Customer,
    DemoWebhookReceipt,
    Handoff,
    Message,
    Product,
    ToolExecution,
    WebhookDelivery,
    WebhookEndpoint,
    ensure_aware,
)
from app.rate_limit import rate_limit_api
from app.security import Principal, require_admin, require_staff
from app.services import handoffs, metrics, webhooks
from app.services.audit import record_audit

router = APIRouter(tags=["admin"], dependencies=[Depends(rate_limit_api)])


def _iso(dt) -> Optional[str]:
    return ensure_aware(dt).isoformat() if dt else None


# ----------------------------------------------------------------- metrics
@router.get("/admin/metrics")
def get_admin_metrics(_: Principal = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    return metrics.compute_metrics(db)


# ----------------------------------------------------------------- conversations (staff)
@router.get("/admin/conversations")
def list_admin_conversations(
    status: Optional[str] = Query(default=None),
    _: Principal = Depends(require_staff),
    db: Session = Depends(get_db),
) -> list[dict]:
    q = select(Conversation).order_by(Conversation.updated_at.desc()).limit(100)
    if status:
        q = q.where(Conversation.status == status)
    convs = list(db.execute(q).scalars())
    out = []
    for c in convs:
        cust = db.get(Customer, c.customer_id) if c.customer_id else None
        cnt = int(db.execute(select(func.count(Message.id)).where(Message.conversation_id == c.id)).scalar() or 0)
        out.append(
            {
                "id": c.id,
                "customer_id": c.customer_id,
                "customer_name": cust.name if cust else None,
                "status": c.status,
                "channel": c.channel,
                "message_count": cnt,
                "created_at": _iso(c.created_at),
                "updated_at": _iso(c.updated_at),
            }
        )
    return out


@router.get("/admin/conversations/{conversation_id}")
def get_admin_conversation(
    conversation_id: str,
    _: Principal = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict:
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError("Percakapan tidak ditemukan.", code="CONVERSATION_NOT_FOUND")
    cust = db.get(Customer, conv.customer_id) if conv.customer_id else None
    msgs = list(db.execute(select(Message).where(Message.conversation_id == conv.id).order_by(Message.created_at)).scalars())
    texs = list(
        db.execute(select(ToolExecution).where(ToolExecution.conversation_id == conv.id).order_by(ToolExecution.created_at)).scalars()
    )
    hos = list(db.execute(select(Handoff).where(Handoff.conversation_id == conv.id).order_by(Handoff.created_at)).scalars())
    return {
        "conversation": {
            "id": conv.id,
            "customer_id": conv.customer_id,
            "customer_name": cust.name if cust else None,
            "status": conv.status,
            "channel": conv.channel,
            "message_count": len(msgs),
            "created_at": _iso(conv.created_at),
            "updated_at": _iso(conv.updated_at),
        },
        "messages": [orchestrator.message_to_dict(m) for m in msgs],
        "tool_executions": [_tex_to_dict(t) for t in texs],
        "handoffs": [handoffs.handoff_to_dict(h) for h in hos],
    }


# ----------------------------------------------------------------- tool executions & audit logs
def _tex_to_dict(t: ToolExecution) -> dict:
    return {
        "id": t.id,
        "conversation_id": t.conversation_id,
        "tool_name": t.tool_name,
        "status": t.status,
        "duration_ms": t.duration_ms,
        "error_code": t.error_code,
        "input_redacted": t.input_redacted,
        "created_at": _iso(t.created_at),
    }


@router.get("/admin/tool-executions")
def list_tool_executions(
    limit: int = Query(default=100, ge=1, le=500),
    _: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = list(db.execute(select(ToolExecution).order_by(ToolExecution.created_at.desc()).limit(limit)).scalars())
    return [_tex_to_dict(t) for t in rows]


@router.get("/admin/audit-logs")
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    _: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = list(db.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)).scalars())
    return [
        {
            "id": str(a.id),
            "actor": a.actor,
            "action": a.action,
            "resource_id": a.resource_id,
            "outcome": a.outcome,
            "timestamp": _iso(a.timestamp),
            "metadata_redacted": a.metadata_redacted,
        }
        for a in rows
    ]


# ----------------------------------------------------------------- handoff queue (staff)
class HandoffNoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    note: str = Field(..., min_length=1, max_length=2000)


class HandoffReplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(..., min_length=1, max_length=4000)


@router.get("/admin/handoffs")
def list_handoffs(
    status: Optional[str] = Query(default=None),
    _: Principal = Depends(require_staff),
    db: Session = Depends(get_db),
) -> list[dict]:
    q = select(Handoff).order_by(Handoff.created_at.desc()).limit(100)
    if status:
        q = q.where(Handoff.status == status)
    rows = list(db.execute(q).scalars())
    return [handoffs.handoff_to_dict(h, db=db, detail=True) for h in rows]


@router.post("/admin/handoffs/{handoff_id}/assign")
def assign_handoff(
    handoff_id: str,
    p: Principal = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict:
    h = handoffs.get_handoff(db, handoff_id)
    handoffs.assign(db, h, p.email, p.actor)
    db.commit()
    return handoffs.handoff_to_dict(h, db=db, detail=True)


@router.post("/admin/handoffs/{handoff_id}/notes")
def add_handoff_note(
    handoff_id: str,
    body: HandoffNoteRequest,
    p: Principal = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict:
    h = handoffs.get_handoff(db, handoff_id)
    handoffs.add_note(db, h, p.email, body.note, p.actor)
    db.commit()
    return handoffs.handoff_to_dict(h, db=db, detail=True)


@router.post("/admin/handoffs/{handoff_id}/reply")
def reply_handoff(
    handoff_id: str,
    body: HandoffReplyRequest,
    p: Principal = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict:
    h = handoffs.get_handoff(db, handoff_id)
    msg = handoffs.operator_reply(db, h, p.email, body.message, p.actor)
    db.commit()
    return orchestrator.message_to_dict(msg)


@router.post("/admin/handoffs/{handoff_id}/resolve")
def resolve_handoff(
    handoff_id: str,
    bg: BackgroundTasks,
    p: Principal = Depends(require_staff),
    db: Session = Depends(get_db),
) -> dict:
    h = handoffs.get_handoff(db, handoff_id)
    handoffs.resolve(db, h, p.actor)
    db.commit()
    bg.add_task(_kick_webhooks_async)
    return handoffs.handoff_to_dict(h, db=db, detail=True)


# ----------------------------------------------------------------- webhooks (admin)
class WebhookEndpointCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    url: str = Field(..., min_length=8, max_length=500)
    description: Optional[str] = Field(default="", max_length=255)
    event_types: list[str] = Field(default_factory=list)


class WebhookEndpointUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    url: Optional[str] = Field(default=None, min_length=8, max_length=500)
    is_active: Optional[bool] = None
    event_types: Optional[list[str]] = None


class WebhookTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    endpoint_id: str = Field(..., min_length=3, max_length=60)


class DemoReceiverConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fail_mode: bool


def _ep_to_dict(ep: WebhookEndpoint) -> dict:
    return {
        "id": ep.id,
        "url": ep.url,
        "description": ep.description,
        "event_types": ep.event_types or [],
        "is_active": ep.is_active,
        "created_at": _iso(ep.created_at),
    }


@router.get("/admin/webhooks/endpoints")
def list_webhook_endpoints(_: Principal = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    eps = list(db.execute(select(WebhookEndpoint).order_by(WebhookEndpoint.created_at.desc())).scalars())
    return [_ep_to_dict(e) for e in eps]


@router.post("/admin/webhooks/endpoints", status_code=201)
def create_webhook_endpoint(
    body: WebhookEndpointCreate,
    p: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    url = webhooks.validate_endpoint_url(body.url)
    types = webhooks.validate_event_types(body.event_types)
    ep = WebhookEndpoint(url=url, description=body.description or "", event_types=types, is_active=True)
    db.add(ep)
    db.flush()
    record_audit(db, p.actor, "webhook.endpoint_create", "success", ep.id, {"url": url, "event_types": types})
    db.commit()
    return _ep_to_dict(ep)


@router.patch("/admin/webhooks/endpoints/{endpoint_id}")
def patch_webhook_endpoint(
    endpoint_id: str,
    body: WebhookEndpointUpdate,
    p: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    ep = db.get(WebhookEndpoint, endpoint_id)
    if ep is None:
        raise NotFoundError("Endpoint webhook tidak ditemukan.", code="ENDPOINT_NOT_FOUND")
    if body.url is not None:
        ep.url = webhooks.validate_endpoint_url(body.url)
    if body.event_types is not None:
        ep.event_types = webhooks.validate_event_types(body.event_types)
    if body.is_active is not None:
        ep.is_active = body.is_active
    record_audit(db, p.actor, "webhook.endpoint_update", "success", ep.id, {"is_active": ep.is_active, "url": ep.url})
    db.commit()
    return _ep_to_dict(ep)


@router.get("/admin/webhooks/deliveries")
def list_webhook_deliveries(
    limit: int = Query(default=100, ge=1, le=500),
    _: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = list(
        db.execute(
            select(WebhookDelivery)
            .options(selectinload(WebhookDelivery.event), selectinload(WebhookDelivery.endpoint))
            .order_by(WebhookDelivery.created_at.desc())
            .limit(limit)
        ).scalars()
    )
    return [webhooks.delivery_to_dict(d) for d in rows]


@router.post("/admin/webhooks/deliveries/{delivery_id}/replay")
def replay_webhook_delivery(
    delivery_id: str,
    bg: BackgroundTasks,
    p: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    d = webhooks.replay_delivery(db, delivery_id, p.actor)
    db.commit()
    bg.add_task(_kick_webhooks_async)
    return webhooks.delivery_to_dict(d)


@router.post("/webhooks/test")
def test_webhook_endpoint(
    body: WebhookTestRequest,
    bg: BackgroundTasks,
    p: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    ep = db.get(WebhookEndpoint, body.endpoint_id)
    if ep is None:
        raise NotFoundError("Endpoint webhook tidak ditemukan.", code="ENDPOINT_NOT_FOUND")
    evt = webhooks.emit_event(
        db,
        "webhook.test",
        {"message": "Event uji konfigurasi webhook", "endpoint_id": ep.id},
        only_endpoint_id=ep.id,
    )
    record_audit(db, p.actor, "webhook.test", "success", ep.id, {"event_id": evt.id})
    db.commit()
    delivery = db.execute(
        select(WebhookDelivery)
        .options(selectinload(WebhookDelivery.event), selectinload(WebhookDelivery.endpoint))
        .where(WebhookDelivery.event_id == evt.id, WebhookDelivery.endpoint_id == ep.id)
    ).scalar_one()
    bg.add_task(_kick_webhooks_async)
    return webhooks.delivery_to_dict(delivery)


@router.get("/admin/webhooks/demo-receiver")
def get_demo_receiver(_: Principal = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    rows = list(db.execute(select(DemoWebhookReceipt).order_by(DemoWebhookReceipt.id.desc()).limit(30)).scalars())
    return {
        "fail_mode": webhooks.get_demo_fail_mode(db),
        "received": [
            {
                "event_id": r.event_id,
                "event_type": r.event_type,
                "signature_valid": r.signature_valid,
                "received_at": _iso(r.received_at),
                "payload": r.payload,
            }
            for r in rows
        ],
    }


@router.post("/admin/webhooks/demo-receiver")
def post_demo_receiver(
    body: DemoReceiverConfig,
    p: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    webhooks.set_demo_fail_mode(db, body.fail_mode)
    record_audit(db, p.actor, "webhook.demo_fail_mode", "success", None, {"fail_mode": body.fail_mode})
    db.commit()
    return get_demo_receiver(p, db)


# ----------------------------------------------------------------- products (admin)
class ProductCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    sku: str = Field(..., min_length=2, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    name: str = Field(..., min_length=2, max_length=160)
    description: Optional[str] = Field(default="", max_length=1000)
    price: int = Field(..., ge=100, le=100_000_000)
    stock_qty: int = Field(default=0, ge=0, le=100_000)
    is_active: bool = True


class ProductPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    price: Optional[int] = Field(default=None, ge=100, le=100_000_000)
    stock_qty: Optional[int] = Field(default=None, ge=0, le=100_000)
    is_active: Optional[bool] = None


@router.get("/admin/products")
def list_admin_products(_: Principal = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    rows = list(db.execute(select(Product).order_by(Product.id)).scalars())
    return [
        {
            "id": str(p.id),
            "sku": p.sku,
            "name": p.name,
            "price": p.price,
            "stock_qty": p.stock_qty,
            "is_active": p.is_active,
        }
        for p in rows
    ]


@router.post("/admin/products", status_code=201)
def create_admin_product(
    body: ProductCreateRequest,
    p: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    sku_norm = body.sku.upper()
    existing = db.execute(select(Product).where(func.upper(Product.sku) == sku_norm)).scalar_one_or_none()
    if existing is not None:
        raise ConflictError(f"SKU '{sku_norm}' sudah terdaftar.", code="SKU_ALREADY_EXISTS")
    prod = Product(
        sku=sku_norm,
        name=body.name,
        description=body.description or "",
        price=body.price,
        stock_qty=body.stock_qty,
        is_active=body.is_active,
    )
    db.add(prod)
    db.flush()
    record_audit(
        db,
        p.actor,
        "product.create",
        "success",
        prod.sku,
        {"name": prod.name, "price": prod.price, "stock_qty": prod.stock_qty, "is_active": prod.is_active},
    )
    db.commit()
    return {
        "id": str(prod.id),
        "sku": prod.sku,
        "name": prod.name,
        "price": prod.price,
        "stock_qty": prod.stock_qty,
        "is_active": prod.is_active,
    }


@router.patch("/admin/products/{product_id}")
def patch_admin_product(
    product_id: int,
    body: ProductPatchRequest,
    p: Principal = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    prod = db.get(Product, product_id)
    if prod is None:
        raise NotFoundError("Produk tidak ditemukan.", code="PRODUCT_NOT_FOUND")
    if body.price is not None:
        prod.price = body.price
    if body.stock_qty is not None:
        prod.stock_qty = body.stock_qty
    if body.is_active is not None:
        prod.is_active = body.is_active
    record_audit(
        db,
        p.actor,
        "product.update",
        "success",
        prod.sku,
        {"price": prod.price, "stock_qty": prod.stock_qty, "is_active": prod.is_active},
    )
    db.commit()
    return {
        "id": str(prod.id),
        "sku": prod.sku,
        "name": prod.name,
        "price": prod.price,
        "stock_qty": prod.stock_qty,
        "is_active": prod.is_active,
    }
