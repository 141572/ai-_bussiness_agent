"""Order domain logic: ownership checks, quoting, stock/price validation, idempotent creation."""
from __future__ import annotations

import re
from datetime import timedelta
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.errors import ConflictError, DomainError, ValidationFailed
from app.models import Customer, Order, OrderItem, OrderSequence, Product, utcnow
from app.security import Principal
from app.services.audit import record_audit

ORDER_ID_RE = re.compile(r"^ORD-\d{5,}$")
MAX_QTY_PER_ITEM = 50
MAX_ITEMS = 10

STATUS_LABELS = {
    "created": "Pesanan diterima",
    "processing": "Sedang diproses",
    "shipped": "Dalam pengiriman",
    "delivered": "Telah diterima",
    "cancelled": "Dibatalkan",
}


class OrderNotAccessible(DomainError):
    """Same public response for 'not found' and 'not yours' to avoid ID enumeration."""

    status_code = 404
    code = "ORDER_NOT_ACCESSIBLE"

    def __init__(self, internal_reason: str):
        super().__init__("Pesanan tidak ditemukan atau bukan milik akun Anda.")
        self.internal_reason = internal_reason  # "not_found" | "not_owner"


def normalize_order_id(order_id: str) -> str:
    oid = (order_id or "").strip().upper()
    if not ORDER_ID_RE.match(oid):
        raise ValidationFailed("Format nomor pesanan tidak valid. Contoh format: ORD-10025.", code="INVALID_ORDER_ID")
    return oid


def get_order_for(db: Session, principal: Principal, order_id: str) -> Order:
    oid = normalize_order_id(order_id)
    order = db.execute(
        select(Order).options(selectinload(Order.items).selectinload(OrderItem.product)).where(Order.id == oid)
    ).scalar_one_or_none()
    if order is None:
        raise OrderNotAccessible("not_found")
    if not principal.is_staff and order.customer_id != principal.customer_id:
        record_audit(db, principal.actor, "order.access_denied", "denied", oid, {"reason": "not_owner"})
        raise OrderNotAccessible("not_owner")
    return order


def order_to_dict(order: Order) -> dict:
    return {
        "id": order.id,
        "order_id": order.id,
        "status": order.status,
        "status_label": STATUS_LABELS.get(order.status, order.status),
        "items": [
            {
                "sku": it.product.sku,
                "name": it.product.name,
                "quantity": it.quantity,
                "unit_price": it.unit_price,
                "subtotal": it.unit_price * it.quantity,
            }
            for it in order.items
        ],
        "total_amount": order.total_amount,
        "currency": "IDR",
        "address": order.address,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "updated_at": order.updated_at.isoformat() if order.updated_at else None,
        "estimated_delivery": order.estimated_delivery.isoformat() if order.estimated_delivery else None,
    }


def list_orders_for(db: Session, principal: Principal, limit: int = 50) -> list[Order]:
    q = select(Order).options(selectinload(Order.items).selectinload(OrderItem.product)).order_by(Order.created_at.desc())
    if not principal.is_staff:
        q = q.where(Order.customer_id == principal.customer_id)
    return list(db.execute(q.limit(limit)).scalars())


def search_products(db: Session, query: str = "", limit: int = 8) -> list[dict]:
    products = list(db.execute(select(Product).where(Product.is_active.is_(True)).order_by(Product.id)).scalars())
    tokens = [t for t in re.findall(r"[a-z0-9]+", (query or "").lower()) if len(t) > 2]
    if tokens:
        scored = []
        for p in products:
            hay = f"{p.sku} {p.name} {p.description}".lower()
            score = sum(1 for t in tokens if t in hay)
            if score:
                scored.append((score, p))
        scored.sort(key=lambda x: -x[0])
        if scored:
            best = scored[0][0]
            products = [p for s, p in scored if s == best]
        else:
            products = []
    return [
        {"sku": p.sku, "name": p.name, "price": p.price, "in_stock": p.stock_qty > 0, "stock_qty": p.stock_qty}
        for p in products[:limit]
    ]


def _validate_address(address: str) -> str:
    addr = (address or "").strip()
    if len(addr) < 10:
        raise ValidationFailed("Alamat pengiriman terlalu singkat. Mohon berikan alamat lengkap.", code="INVALID_ADDRESS")
    if len(addr) > 300:
        raise ValidationFailed("Alamat pengiriman terlalu panjang.", code="INVALID_ADDRESS")
    return addr


def quote_order(db: Session, items: Iterable[dict], address: str, lock: bool = False) -> dict:
    """Validate items against the catalog (backend is source of truth for price & stock)."""
    items = list(items)
    if not items:
        raise ValidationFailed("Pesanan harus memiliki minimal satu produk.", code="EMPTY_ORDER")
    if len(items) > MAX_ITEMS:
        raise ValidationFailed(f"Maksimal {MAX_ITEMS} jenis produk per pesanan.", code="TOO_MANY_ITEMS")
    addr = _validate_address(address)

    merged: dict[str, int] = {}
    for it in items:
        sku = str(it.get("sku", "")).strip().upper()
        qty = it.get("quantity")
        if not sku:
            raise ValidationFailed("SKU produk wajib diisi.", code="INVALID_SKU")
        if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1 or qty > MAX_QTY_PER_ITEM:
            raise ValidationFailed(f"Jumlah produk harus bilangan bulat 1–{MAX_QTY_PER_ITEM}.", code="INVALID_QUANTITY")
        merged[sku] = merged.get(sku, 0) + qty

    q = select(Product).where(Product.sku.in_(list(merged)))
    if lock:
        q = q.with_for_update()
    products = {p.sku: p for p in db.execute(q).scalars()}

    lines, total = [], 0
    for sku, qty in merged.items():
        p = products.get(sku)
        if p is None or not p.is_active:
            raise ValidationFailed(f"Produk dengan SKU {sku} tidak tersedia di katalog.", code="UNKNOWN_PRODUCT")
        if p.stock_qty < qty:
            raise ValidationFailed(
                f"Stok {p.name} tidak mencukupi (tersedia {p.stock_qty}).", code="INSUFFICIENT_STOCK"
            )
        subtotal = p.price * qty
        total += subtotal
        lines.append({"product_id": p.id, "sku": p.sku, "name": p.name, "quantity": qty, "unit_price": p.price, "subtotal": subtotal})
    return {"items": lines, "address": addr, "total_amount": total, "currency": "IDR"}


def _next_order_id(db: Session) -> str:
    seq = OrderSequence()
    db.add(seq)
    db.flush()
    return f"ORD-{10000 + seq.id}"


def create_order(
    db: Session,
    *,
    actor: str,
    customer_id: str,
    items: list[dict],
    address: str,
    idempotency_key: str,
    source: str,
    pending_action_id: Optional[str] = None,
) -> tuple[Order, bool]:
    """Create an order exactly once per idempotency key. Returns (order, created_now)."""
    if not idempotency_key or len(idempotency_key) > 120:
        raise ValidationFailed("Idempotency key wajib (maks. 120 karakter).", code="IDEMPOTENCY_KEY_REQUIRED")

    existing = db.execute(select(Order).where(Order.idempotency_key == idempotency_key)).scalar_one_or_none()
    if existing is not None:
        if existing.customer_id != customer_id:
            raise ConflictError("Idempotency key sudah digunakan.", code="IDEMPOTENCY_CONFLICT")
        return existing, False

    customer = db.get(Customer, customer_id)
    if customer is None or customer.account_status != "active":
        raise ValidationFailed("Akun pelanggan tidak aktif atau tidak ditemukan.", code="CUSTOMER_INACTIVE")

    quote = quote_order(db, items, address, lock=True)
    order = Order(
        id=_next_order_id(db),
        customer_id=customer_id,
        status="created",
        total_amount=quote["total_amount"],
        address=quote["address"],
        source=source,
        idempotency_key=idempotency_key,
        pending_action_id=pending_action_id,
        estimated_delivery=(utcnow() + timedelta(days=3)).date(),
    )
    for line in quote["items"]:
        product = db.get(Product, line["product_id"])
        product.stock_qty -= line["quantity"]
        order.items.append(OrderItem(product_id=line["product_id"], quantity=line["quantity"], unit_price=line["unit_price"]))
    db.add(order)
    try:
        db.flush()
    except IntegrityError:  # concurrent request with same idempotency key
        db.rollback()
        existing = db.execute(select(Order).where(Order.idempotency_key == idempotency_key)).scalar_one()
        return existing, False

    record_audit(
        db, actor, "order.create", "success", order.id,
        {"source": source, "total_amount": order.total_amount, "items": [(l["sku"], l["quantity"]) for l in quote["items"]], "pending_action_id": pending_action_id},
    )
    return order, True
