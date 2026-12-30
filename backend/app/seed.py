"""Idempotent demo seed data matching PRD scenarios (ORD-10025, cross-customer ORD-10026, catalog, accounts)."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import Base, SessionLocal, get_engine
from app.models import (
    Customer,
    Order,
    OrderItem,
    OrderSequence,
    Product,
    User,
    WebhookEndpoint,
    utcnow,
)
from app.security import hash_password


def seed_demo_data(db: Session) -> None:
    # 1. Customers
    budi = db.get(Customer, "CUST-001")
    if budi is None:
        budi = Customer(
            id="CUST-001",
            name="Budi Santoso",
            email="budi@demo.id",
            phone_masked="+62******890",
            account_status="active",
        )
        db.add(budi)

    siti = db.get(Customer, "CUST-002")
    if siti is None:
        siti = Customer(
            id="CUST-002",
            name="Siti Rahayu",
            email="siti@demo.id",
            phone_masked="+62******321",
            account_status="active",
        )
        db.add(siti)
    db.flush()

    # 2. Users (customer, customer-2, operator, admin)
    users_spec = [
        ("usr_budi", "budi@demo.id", "customer", "Budi Santoso", "CUST-001"),
        ("usr_siti", "siti@demo.id", "customer", "Siti Rahayu", "CUST-002"),
        ("usr_cs", "cs@demo.id", "operator", "Rina (Customer Service)", None),
        ("usr_admin", "admin@demo.id", "admin", "Admin Operasional", None),
    ]
    pw_hash = hash_password("demo1234")
    for uid, email, role, name, cid in users_spec:
        existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if existing is None:
            db.add(
                User(
                    id=uid,
                    email=email,
                    password_hash=pw_hash,
                    role=role,
                    display_name=name,
                    customer_id=cid,
                    is_active=True,
                )
            )
    db.flush()

    # 3. Product catalog
    catalog = [
        ("SKU-KOPI-01", "Kopi Arabika Gayo 250g", "Biji/bubuk kopi specialty Aceh Gayo medium roast.", 85_000, 40),
        ("SKU-KOPI-02", "Kopi Toraja Sapan 250g", "Kopi single origin Toraja dengan aroma rempah dan cokelat.", 92_000, 25),
        ("SKU-TEH-01", "Teh Hijau Melati Premium 100g", "Daun teh hijau pilihan dengan bunga melati asli.", 48_000, 60),
        ("SKU-DRIP-01", "V60 Ceramic Dripper Set", "Dripper keramik ukuran 02 beserta 40 kertas filter.", 165_000, 15),
        ("SKU-TUMB-01", "Tumbler Stainless Vacuum 500ml", "Tumbler tahan panas/dingin 12 jam anti bocor.", 135_000, 30),
    ]
    prod_by_sku: dict[str, Product] = {}
    for sku, name, desc, price, stock in catalog:
        p = db.execute(select(Product).where(Product.sku == sku)).scalar_one_or_none()
        if p is None:
            p = Product(sku=sku, name=name, description=desc, price=price, stock_qty=stock, is_active=True)
            db.add(p)
            db.flush()
        prod_by_sku[sku] = p

    # 4. Advance order_sequence to at least 26 so new dynamic orders start at ORD-10027+
    max_seq = int(db.execute(select(func.max(OrderSequence.id))).scalar() or 0)
    if max_seq < 26:
        db.add(OrderSequence(id=26))
        db.flush()

    # 5. Demo orders: ORD-10025 (Budi — PRD Section 4.1 & 15) and ORD-10026 (Siti — cross-customer test AT-02)
    now = utcnow()
    if db.get(Order, "ORD-10025") is None:
        o1 = Order(
            id="ORD-10025",
            customer_id="CUST-001",
            status="shipped",
            total_amount=85_000 * 2 + 135_000,
            address="Jl. Jend. Sudirman No. 45, Kebayoran Baru, Jakarta Selatan",
            source="seed",
            idempotency_key="seed:ORD-10025",
            estimated_delivery=(now + timedelta(days=1)).date(),
        )
        o1.items.append(OrderItem(product_id=prod_by_sku["SKU-KOPI-01"].id, quantity=2, unit_price=85_000))
        o1.items.append(OrderItem(product_id=prod_by_sku["SKU-TUMB-01"].id, quantity=1, unit_price=135_000))
        db.add(o1)

    if db.get(Order, "ORD-10026") is None:
        o2 = Order(
            id="ORD-10026",
            customer_id="CUST-002",
            status="processing",
            total_amount=165_000,
            address="Jl. Asia Afrika No. 12, Sumur Bandung, Kota Bandung",
            source="seed",
            idempotency_key="seed:ORD-10026",
            estimated_delivery=(now + timedelta(days=3)).date(),
        )
        o2.items.append(OrderItem(product_id=prod_by_sku["SKU-DRIP-01"].id, quantity=1, unit_price=165_000))
        db.add(o2)

    # 6. Default signed webhook endpoint pointing to built-in demo receiver
    s = get_settings()
    has_ep = db.execute(select(func.count(WebhookEndpoint.id))).scalar() or 0
    if not has_ep:
        db.add(
            WebhookEndpoint(
                url=s.demo_webhook_url,
                description="Built-in Demo Webhook Receiver (HMAC-SHA256 verified)",
                event_types=["order.created", "handoff.created", "handoff.resolved", "notification.sent", "webhook.test"],
                is_active=True,
            )
        )

    db.commit()


def init_and_seed() -> None:
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_demo_data(db)


if __name__ == "__main__":
    init_and_seed()
    print("Database schema verified and demo seed data applied.")
