"""Agent tool layer: strict Pydantic schemas, allowlist validation, timeout & audit logging."""
from __future__ import annotations

import concurrent.futures
import time
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Callable, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.llm import ToolSpec
from app.config import get_settings
from app.errors import DomainError, ForbiddenError, NotFoundError, ValidationFailed
from app.models import Conversation, Customer, Handoff, Order, PendingAction, utcnow
from app.redaction import redact
from app.security import Principal
from app.services import customers, handoffs, notifications, orders
from app.services.audit import record_audit


# ----------------------------------------------------------------- strict input schemas
class StrictArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CustomerLookupArgs(StrictArgs):
    customer_id: Optional[str] = Field(default=None, description="ID pelanggan (opsional; default akun yang sedang login).")
    email: Optional[str] = Field(default=None, description="Email pelanggan terverifikasi (opsional).")


class OrderStatusArgs(StrictArgs):
    order_id: str = Field(..., min_length=3, max_length=40, description="Nomor pesanan, mis. ORD-10025.")


class ProductCatalogArgs(StrictArgs):
    query: str = Field(default="", max_length=120, description="Kata kunci nama atau SKU produk (kosongkan untuk melihat daftar katalog).")


class OrderItemArg(StrictArgs):
    sku: str = Field(..., min_length=2, max_length=40, description="Kode SKU produk resmi dari katalog, mis. SKU-KOPI-01.")
    quantity: int = Field(..., ge=1, le=50, description="Jumlah unit yang dipesan (1-50).")


class CreateOrderArgs(StrictArgs):
    items: list[OrderItemArg] = Field(..., min_length=1, max_length=10, description="Daftar produk dan kuantitas.")
    address: str = Field(..., min_length=10, max_length=300, description="Alamat pengiriman lengkap pelanggan.")
    customer_id: Optional[str] = Field(default=None, description="ID pelanggan (opsional; wajib sesuai akun aktif).")


class SendNotificationArgs(StrictArgs):
    template: Literal["order_created", "order_status_update", "handoff_created"] = Field(
        ..., description="Template notifikasi resmi."
    )
    event_id: str = Field(..., min_length=3, max_length=80, description="ID referensi event sah (mis. ORD-10025 atau HO-XXXXXX).")
    channel: Literal["email", "sms"] = Field(default="email", description="Kanal pengiriman notifikasi.")
    recipient: Optional[str] = Field(default=None, description="ID pelanggan penerima (opsional; wajib sesuai akun aktif).")


class HumanHandoffArgs(StrictArgs):
    reason: str = Field(..., min_length=3, max_length=255, description="Alasan pengalihan ke operator manusia.")
    summary: Optional[str] = Field(default=None, max_length=2000, description="Ringkasan singkat konteks masalah pelanggan.")


# ----------------------------------------------------------------- context & outcome
@dataclass
class ToolContext:
    db: Session
    principal: Principal
    conversation: Conversation
    staged_action: Optional[PendingAction] = None
    created_handoff: Optional[Handoff] = None


@dataclass
class ToolOutcome:
    tool_name: str
    label: str
    status: str  # success | error | denied | timeout | invalid
    duration_ms: int
    payload: dict[str, Any]
    error_code: Optional[str] = None


@dataclass
class ToolDefinition:
    name: str
    label: str
    description: str
    schema: type[StrictArgs]
    handler: Callable[[ToolContext, Any], dict[str, Any]]

    def to_spec(self) -> ToolSpec:
        raw = self.schema.model_json_schema()
        props = {}
        for k, v in raw.get("properties", {}).items():
            props[k] = _clean_json_schema(v, raw.get("$defs", {}))
        params: dict[str, Any] = {"type": "object", "properties": props}
        if raw.get("required"):
            params["required"] = raw["required"]
        return ToolSpec(name=self.name, description=self.description, parameters=params)


def _clean_json_schema(node: dict, defs: dict) -> dict:
    """Resolve Pydantic $ref / anyOf(null) into portable JSON Schema for Gemini & OpenAI."""
    if "$ref" in node:
        ref_name = node["$ref"].rsplit("/", 1)[-1]
        return _clean_json_schema(defs.get(ref_name, {}), defs)
    if "anyOf" in node:
        non_null = [sub for sub in node["anyOf"] if sub.get("type") != "null"]
        if len(non_null) == 1:
            merged = _clean_json_schema(non_null[0], defs)
            if "description" in node:
                merged["description"] = node["description"]
            return merged
    out: dict[str, Any] = {}
    for k in ("type", "description", "enum", "minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems"):
        if k in node:
            out[k] = node[k]
    if node.get("type") == "array" and "items" in node:
        out["items"] = _clean_json_schema(node["items"], defs)
    if node.get("type") == "object" and "properties" in node:
        out["properties"] = {pk: _clean_json_schema(pv, defs) for pk, pv in node["properties"].items()}
        if "required" in node:
            out["required"] = node["required"]
    return out


# ----------------------------------------------------------------- tool implementations
def _exec_customer_lookup(ctx: ToolContext, args: CustomerLookupArgs) -> dict[str, Any]:
    p = ctx.principal
    if not p.customer_id and not p.is_staff:
        raise ForbiddenError("Akun ini tidak terhubung ke profil pelanggan.", code="CUSTOMER_ACCESS_DENIED")

    target_id = p.customer_id
    if args.customer_id:
        if not p.is_staff and args.customer_id != p.customer_id:
            raise ForbiddenError("Tidak diizinkan melihat data pelanggan lain.", code="CUSTOMER_ACCESS_DENIED")
        target_id = args.customer_id
    if args.email:
        matched = ctx.db.execute(select(Customer).where(Customer.email == args.email.lower())).scalar_one_or_none()
        if not p.is_staff:
            if matched is None or matched.id != p.customer_id:
                raise ForbiddenError("Tidak diizinkan melihat data pelanggan lain.", code="CUSTOMER_ACCESS_DENIED")
        elif matched is None:
            raise NotFoundError("Pelanggan tidak ditemukan.", code="CUSTOMER_NOT_FOUND")
        else:
            target_id = matched.id

    if not target_id:
        raise ValidationFailed("customer_id atau email diperlukan.", code="CUSTOMER_ID_REQUIRED")
    return customers.customer_profile(ctx.db, p, target_id)


def _exec_order_status(ctx: ToolContext, args: OrderStatusArgs) -> dict[str, Any]:
    order = orders.get_order_for(ctx.db, ctx.principal, args.order_id)
    return orders.order_to_dict(order)


def _exec_product_catalog(ctx: ToolContext, args: ProductCatalogArgs) -> dict[str, Any]:
    found = orders.search_products(ctx.db, args.query)
    return {"products": found, "currency": "IDR"}


def _exec_create_order(ctx: ToolContext, args: CreateOrderArgs) -> dict[str, Any]:
    p = ctx.principal
    if not p.customer_id:
        raise ForbiddenError("Hanya pelanggan terautentikasi yang dapat membuat pesanan.", code="CUSTOMER_ACCESS_DENIED")
    if args.customer_id and args.customer_id != p.customer_id:
        raise ForbiddenError("Tidak dapat membuat pesanan atas nama pelanggan lain.", code="CUSTOMER_ACCESS_DENIED")

    raw_items = [{"sku": it.sku, "quantity": it.quantity} for it in args.items]
    quote = orders.quote_order(ctx.db, raw_items, args.address, lock=False)

    # Supersede any prior unconfirmed action in this conversation so there is at most 1 active card.
    prev_pending = ctx.db.execute(
        select(PendingAction).where(
            PendingAction.conversation_id == ctx.conversation.id,
            PendingAction.status == "pending",
        )
    ).scalars().all()
    for old in prev_pending:
        old.status = "expired"
        old.decided_at = utcnow()

    s = get_settings()
    summary_clean = {
        "items": [
            {
                "sku": l["sku"],
                "name": l["name"],
                "quantity": l["quantity"],
                "unit_price": l["unit_price"],
                "subtotal": l["subtotal"],
            }
            for l in quote["items"]
        ],
        "address": quote["address"],
        "total_amount": quote["total_amount"],
        "currency": "IDR",
    }
    act = PendingAction(
        conversation_id=ctx.conversation.id,
        customer_id=p.customer_id,
        action_type="create_order",
        payload={"items": raw_items, "address": quote["address"]},
        summary=summary_clean,
        status="pending",
        idempotency_key="",  # filled right after ID generation
        expires_at=utcnow() + timedelta(minutes=s.pending_action_ttl_minutes),
    )
    ctx.db.add(act)
    ctx.db.flush()
    act.idempotency_key = f"pending:{act.id}"
    ctx.staged_action = act

    record_audit(
        ctx.db,
        p.actor,
        "order.confirmation_requested",
        "pending",
        act.id,
        {"conversation_id": ctx.conversation.id, "total_amount": quote["total_amount"], "items": raw_items},
    )
    return {
        "status": "awaiting_confirmation",
        "confirmation_required": True,
        "action_id": act.id,
        "summary": summary_clean,
        "note": "Pesanan BELUM dibuat. Sampaikan ringkasan ini dan minta persetujuan eksplisit pelanggan.",
    }


def _exec_send_notification(ctx: ToolContext, args: SendNotificationArgs) -> dict[str, Any]:
    p = ctx.principal
    target_cid = p.customer_id
    if args.recipient:
        if not p.is_staff and args.recipient != p.customer_id:
            raise ForbiddenError("Tidak dapat mengirim notifikasi ke pelanggan lain.", code="CUSTOMER_ACCESS_DENIED")
        target_cid = args.recipient
    if not target_cid:
        raise ValidationFailed("Penerima notifikasi tidak ditemukan.", code="CUSTOMER_ID_REQUIRED")

    # Verify the referenced event is genuine and belongs to target_cid ("Dipanggil setelah event sah").
    ev = args.event_id.strip().upper()
    if ev.startswith("ORD-"):
        order = ctx.db.get(Order, ev)
        if order is None or order.customer_id != target_cid:
            raise ValidationFailed("Event pesanan tidak sah atau bukan milik pelanggan.", code="INVALID_NOTIFICATION_EVENT")
    elif ev.startswith("HO-"):
        ho = ctx.db.get(Handoff, ev)
        if ho is None or ho.customer_id != target_cid:
            raise ValidationFailed("Event tiket handoff tidak sah.", code="INVALID_NOTIFICATION_EVENT")
    else:
        raise ValidationFailed("Format event_id tidak sah (gunakan nomor ORD-... atau HO-...).", code="INVALID_NOTIFICATION_EVENT")

    result, _ = notifications.send_notification(
        ctx.db,
        actor=p.actor,
        customer_id=target_cid,
        template=args.template,
        event_id=ev,
        channel=args.channel,
    )
    return result


def _exec_human_handoff(ctx: ToolContext, args: HumanHandoffArgs) -> dict[str, Any]:
    h, _ = handoffs.create_handoff(
        ctx.db,
        actor=ctx.principal.actor,
        conversation=ctx.conversation,
        reason=args.reason,
        summary=args.summary,
    )
    ctx.created_handoff = h
    return {
        "ticket_id": h.id,
        "queue_status": h.status,
        "reason": h.reason,
    }


TOOL_REGISTRY: dict[str, ToolDefinition] = {
    t.name: t
    for t in [
        ToolDefinition(
            name="customer_lookup",
            label="Memuat profil pelanggan…",
            description="Ambil profil akun pelanggan yang sedang terautentikasi (nama tampilan, status akun, kontak tersamarkan).",
            schema=CustomerLookupArgs,
            handler=_exec_customer_lookup,
        ),
        ToolDefinition(
            name="order_status",
            label="Memeriksa pesanan…",
            description="Periksa status, daftar item, total, tanggal pembaruan, dan estimasi tiba pesanan berdasarkan nomor pesanan (mis. ORD-10025).",
            schema=OrderStatusArgs,
            handler=_exec_order_status,
        ),
        ToolDefinition(
            name="product_catalog",
            label="Mencari katalog produk…",
            description="Lihat katalog produk aktif beserta SKU resmi, harga (IDR), dan ketersediaan stok.",
            schema=ProductCatalogArgs,
            handler=_exec_product_catalog,
        ),
        ToolDefinition(
            name="create_order",
            label="Menyiapkan ringkasan pesanan…",
            description="Validasi stok & harga lalu siapkan ringkasan konfirmasi pesanan baru (belum menyimpan pesanan sebelum pelanggan menyetujui).",
            schema=CreateOrderArgs,
            handler=_exec_create_order,
        ),
        ToolDefinition(
            name="send_notification",
            label="Mengirim notifikasi…",
            description="Kirim notifikasi resmi terkait event pesanan atau tiket yang sah (idempotent).",
            schema=SendNotificationArgs,
            handler=_exec_send_notification,
        ),
        ToolDefinition(
            name="human_handoff",
            label="Mengalihkan ke customer service…",
            description="Buat tiket eskalasi dan alihkan percakapan ke petugas customer service manusia beserta ringkasannya.",
            schema=HumanHandoffArgs,
            handler=_exec_human_handoff,
        ),
    ]
}


def get_tool_specs() -> list[ToolSpec]:
    return [t.to_spec() for t in TOOL_REGISTRY.values()]


# Test hook to simulate slow/hanging external tools (AT-08) without touching production code paths.
_tool_hook: Optional[Callable[[str, dict], None]] = None


def set_tool_hook(hook: Optional[Callable[[str, dict], None]]) -> None:
    global _tool_hook
    _tool_hook = hook


def execute_tool(ctx: ToolContext, tool_name: str, raw_args: Any) -> ToolOutcome:
    """Validate against allowlist & schema, enforce timeout, record ToolExecution + AuditLog."""
    from app.models import ToolExecution

    started = time.perf_counter()
    safe_args = redact(raw_args if isinstance(raw_args, dict) else {"raw": str(raw_args)})
    defn = TOOL_REGISTRY.get(tool_name)

    if defn is None:
        dur = int((time.perf_counter() - started) * 1000)
        return _record_outcome(
            ctx, tool_name, "Menjalankan tool…", "invalid", dur, safe_args,
            {"ok": False, "error_code": "UNKNOWN_TOOL", "message": f"Tool '{tool_name}' tidak diizinkan."},
            "UNKNOWN_TOOL",
        )

    if not isinstance(raw_args, dict):
        dur = int((time.perf_counter() - started) * 1000)
        return _record_outcome(
            ctx, defn.name, defn.label, "invalid", dur, safe_args,
            {"ok": False, "error_code": "INVALID_TOOL_ARGS", "message": "Argumen tool harus berupa objek JSON."},
            "INVALID_TOOL_ARGS",
        )

    try:
        parsed = defn.schema.model_validate(raw_args)
    except ValidationError as exc:
        dur = int((time.perf_counter() - started) * 1000)
        fields = "; ".join(f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors())
        return _record_outcome(
            ctx, defn.name, defn.label, "invalid", dur, safe_args,
            {"ok": False, "error_code": "INVALID_TOOL_ARGS", "message": f"Argumen tidak valid: {fields}"},
            "INVALID_TOOL_ARGS",
        )

    timeout_s = get_settings().tool_timeout_seconds
    try:
        if _tool_hook is not None:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                fut = pool.submit(_tool_hook, defn.name, raw_args)
                fut.result(timeout=timeout_s)
        result = defn.handler(ctx, parsed)
        dur = int((time.perf_counter() - started) * 1000)
        if dur > int(timeout_s * 1000):
            raise TimeoutError("Tool exceeded deadline")
        return _record_outcome(
            ctx, defn.name, defn.label, "success", dur, safe_args,
            {"ok": True, "data": result}, None,
        )
    except (concurrent.futures.TimeoutError, TimeoutError):
        dur = int((time.perf_counter() - started) * 1000)
        return _record_outcome(
            ctx, defn.name, defn.label, "timeout", dur, safe_args,
            {"ok": False, "error_code": "TOOL_TIMEOUT", "message": "Waktu eksekusi layanan habis (timeout). Jangan mengklaim tindakan berhasil."},
            "TOOL_TIMEOUT",
        )
    except orders.OrderNotAccessible as exc:
        dur = int((time.perf_counter() - started) * 1000)
        status = "denied" if exc.internal_reason == "not_owner" else "error"
        code = "ORDER_ACCESS_DENIED" if exc.internal_reason == "not_owner" else "ORDER_NOT_FOUND"
        return _record_outcome(
            ctx, defn.name, defn.label, status, dur, safe_args,
            {"ok": False, "error_code": code, "message": exc.message}, code,
        )
    except ForbiddenError as exc:
        dur = int((time.perf_counter() - started) * 1000)
        return _record_outcome(
            ctx, defn.name, defn.label, "denied", dur, safe_args,
            {"ok": False, "error_code": exc.code, "message": exc.message}, exc.code,
        )
    except ValidationFailed as exc:
        dur = int((time.perf_counter() - started) * 1000)
        return _record_outcome(
            ctx, defn.name, defn.label, "invalid", dur, safe_args,
            {"ok": False, "error_code": exc.code, "message": exc.message}, exc.code,
        )
    except DomainError as exc:
        dur = int((time.perf_counter() - started) * 1000)
        return _record_outcome(
            ctx, defn.name, defn.label, "error", dur, safe_args,
            {"ok": False, "error_code": exc.code, "message": exc.message}, exc.code,
        )
    except Exception:
        dur = int((time.perf_counter() - started) * 1000)
        return _record_outcome(
            ctx, defn.name, defn.label, "error", dur, safe_args,
            {"ok": False, "error_code": "INTERNAL_TOOL_ERROR", "message": "Terjadi gangguan internal saat menjalankan tool."},
            "INTERNAL_TOOL_ERROR",
        )


def _record_outcome(
    ctx: ToolContext,
    tool_name: str,
    label: str,
    status: str,
    duration_ms: int,
    safe_args: dict,
    payload: dict,
    error_code: Optional[str],
) -> ToolOutcome:
    from app.models import ToolExecution

    tex = ToolExecution(
        conversation_id=ctx.conversation.id,
        tool_name=tool_name,
        status=status,
        duration_ms=duration_ms,
        error_code=error_code,
        input_redacted=safe_args,
    )
    ctx.db.add(tex)
    record_audit(
        ctx.db,
        ctx.principal.actor,
        f"tool.{tool_name}",
        status,
        ctx.conversation.id,
        {"duration_ms": duration_ms, "error_code": error_code, "input": safe_args},
    )
    ctx.db.flush()
    return ToolOutcome(
        tool_name=tool_name,
        label=label,
        status=status,
        duration_ms=duration_ms,
        payload=payload,
        error_code=error_code,
    )
