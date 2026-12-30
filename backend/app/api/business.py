"""Direct REST API for catalog, customer profile, orders, and webhook demo receiver (PRD 7.2)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.chat import _kick_webhooks_async
from app.db import get_db
from app.errors import ForbiddenError, ValidationFailed
from app.models import Product
from app.rate_limit import rate_limit_api
from app.security import Principal, get_current_principal
from app.services import customers, notifications, orders, webhooks

router = APIRouter(tags=["business"], dependencies=[Depends(rate_limit_api)])


class DirectOrderItem(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    sku: str = Field(..., min_length=2, max_length=40)
    quantity: int = Field(..., ge=1, le=50)


class DirectOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    items: list[DirectOrderItem] = Field(..., min_length=1, max_length=10)
    address: str = Field(..., min_length=10, max_length=300)
    confirmed: bool = Field(..., description="Wajib bernilai true sebagai konfirmasi eksplisit.")


@router.get("/products")
def list_products(
    _: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = list(db.execute(select(Product).where(Product.is_active.is_(True)).order_by(Product.id)).scalars())
    return [
        {"id": str(p.id), "sku": p.sku, "name": p.name, "price": p.price, "stock_qty": p.stock_qty}
        for p in rows
    ]


@router.get("/customers/{customer_id}")
def get_customer(
    customer_id: str,
    p: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    return customers.customer_profile(db, p, customer_id)


@router.get("/orders")
def list_orders(
    p: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> list[dict]:
    return [orders.order_to_dict(o) for o in orders.list_orders_for(db, p)]


@router.get("/orders/{order_id}")
def get_order(
    order_id: str,
    p: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    order = orders.get_order_for(db, p, order_id)
    return orders.order_to_dict(order)


@router.post("/orders", status_code=201)
def post_order(
    body: DirectOrderRequest,
    bg: BackgroundTasks,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    p: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    if not p.customer_id:
        raise ForbiddenError("Hanya akun pelanggan yang dapat membuat pesanan.", code="CUSTOMER_ACCESS_DENIED")
    if not body.confirmed:
        raise ValidationFailed("Konfirmasi eksplisit (confirmed=true) wajib disertakan.", code="CONFIRMATION_REQUIRED")
    if not idempotency_key:
        raise ValidationFailed("Header Idempotency-Key wajib disertakan.", code="IDEMPOTENCY_KEY_REQUIRED")

    order, created_now = orders.create_order(
        db,
        actor=p.actor,
        customer_id=p.customer_id,
        items=[{"sku": it.sku, "quantity": it.quantity} for it in body.items],
        address=body.address,
        idempotency_key=f"api:{p.customer_id}:{idempotency_key}",
        source="api",
    )
    if created_now:
        webhooks.emit_event(
            db,
            "order.created",
            {"order_id": order.id, "status": order.status, "total_amount": order.total_amount, "currency": "IDR"},
        )
        notifications.send_notification(
            db, actor=p.actor, customer_id=p.customer_id, template="order_created", event_id=order.id
        )
    db.commit()
    bg.add_task(_kick_webhooks_async)
    # Reload items relationship cleanly
    full = orders.get_order_for(db, p, order.id)
    return orders.order_to_dict(full)


@router.post("/webhooks/receiver/demo")
async def demo_webhook_receiver(
    request: Request,
    db: Session = Depends(get_db),
) -> JSONResponse:
    body = await request.body()
    ts = request.headers.get("X-Webhook-Timestamp", "")
    sig = request.headers.get("X-Webhook-Signature", "")
    code, payload = webhooks.receive_demo(db, body, ts, sig)
    db.commit()
    return JSONResponse(status_code=code, content=payload)
