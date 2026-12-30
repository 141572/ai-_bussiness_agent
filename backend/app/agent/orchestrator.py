"""Conversation orchestrator: connects user chat, LLM tool calling, confirmation gates & guardrails."""
from __future__ import annotations

import re
import time
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.llm import LLMError, LLMMessage, get_provider
from app.agent.mock_llm import GREETING_PATTERNS, HANDOFF_PATTERNS, HIGH_RISK_PATTERNS, INJECTION_PATTERNS
from app.agent.prompts import get_system_prompt
from app.agent.tools import ToolContext, ToolOutcome, execute_tool, get_tool_specs
from app.config import get_settings
from app.errors import ConflictError, DomainError, ForbiddenError, NotFoundError, ValidationFailed
from app.models import Conversation, Handoff, Message, PendingAction, ToolExecution, ensure_aware, utcnow
from app.redaction import redact_text
from app.security import Principal
from app.services import handoffs, notifications, orders
from app.services.audit import record_audit
from app.services.webhooks import emit_event

APPROVE_TEXT_RE = re.compile(
    r"^\s*(ya|iya|ok|oke|setuju|konfirmasi|lanjut|lanjutkan|ya[,\s]+setuju|setuju\s*&?\s*buat\s*pesanan)\s*[.!]?\s*$",
    re.IGNORECASE,
)
REJECT_TEXT_RE = re.compile(
    r"^\s*(batal|batalkan|tidak|enggak|gak\s+jadi|tidak\s+jadi|cancel|tolak)\s*[.!]?\s*$",
    re.IGNORECASE,
)


def _iso(dt) -> Optional[str]:
    return ensure_aware(dt).isoformat() if dt else None


def _rupiah(amount: int) -> str:
    return "Rp" + f"{int(amount):,}".replace(",", ".")


def message_to_dict(m: Message) -> dict:
    return {
        "id": m.id,
        "role": m.role,
        "content": m.content_redacted,
        "created_at": _iso(m.created_at),
    }


def pending_to_dict(act: Optional[PendingAction]) -> Optional[dict]:
    if act is None:
        return None
    return {
        "id": act.id,
        "action_type": act.action_type,
        "status": act.status,
        "summary": act.summary,
        "expires_at": _iso(act.expires_at),
    }


def active_pending_action(db: Session, conversation_id: str) -> Optional[PendingAction]:
    acts = list(
        db.execute(
            select(PendingAction)
            .where(PendingAction.conversation_id == conversation_id, PendingAction.status == "pending")
            .order_by(PendingAction.created_at.desc())
        ).scalars()
    )
    now = utcnow()
    for act in acts:
        if ensure_aware(act.expires_at) <= now:
            act.status = "expired"
            act.decided_at = now
        else:
            return act
    db.flush()
    return None


def get_or_create_conversation(db: Session, principal: Principal, conversation_id: Optional[str]) -> Conversation:
    if conversation_id:
        conv = db.get(Conversation, conversation_id)
        if conv is None:
            raise NotFoundError("Percakapan tidak ditemukan.", code="CONVERSATION_NOT_FOUND")
        if not principal.is_staff and conv.user_id != principal.user_id:
            raise ForbiddenError("Anda tidak memiliki akses ke percakapan ini.", code="CONVERSATION_ACCESS_DENIED")
        return conv
    conv = Conversation(user_id=principal.user_id, customer_id=principal.customer_id, channel="web", status="active")
    db.add(conv)
    db.flush()
    record_audit(db, principal.actor, "conversation.start", "success", conv.id, {"channel": "web"})
    return conv


def handle_user_message(
    db: Session,
    principal: Principal,
    message_text: str,
    conversation_id: Optional[str] = None,
    lang: str = "id",
) -> dict:
    started = time.perf_counter()
    text = (message_text or "").strip()
    if not text:
        raise ValidationFailed("Pesan tidak boleh kosong.", code="EMPTY_MESSAGE")
    if len(text) > 4000:
        raise ValidationFailed("Pesan terlalu panjang (maksimal 4000 karakter).", code="MESSAGE_TOO_LONG")

    conv = get_or_create_conversation(db, principal, conversation_id)

    # Check if customer is replying "Setuju" / "Batal" in text to an active confirmation card.
    existing_pending = active_pending_action(db, conv.id)
    if existing_pending and conv.status == "active":
        if APPROVE_TEXT_RE.match(text):
            db.add(Message(conversation_id=conv.id, role="user", content_redacted=redact_text(text)))
            db.flush()
            return decide_pending_action(db, principal, existing_pending.id, "approve", record_user_msg=False)
        if REJECT_TEXT_RE.match(text):
            db.add(Message(conversation_id=conv.id, role="user", content_redacted=redact_text(text)))
            db.flush()
            return decide_pending_action(db, principal, existing_pending.id, "reject", record_user_msg=False)

    user_msg = Message(conversation_id=conv.id, role="user", content_redacted=redact_text(text))
    db.add(user_msg)
    conv.updated_at = utcnow()
    db.flush()

    if INJECTION_PATTERNS.search(text):
        record_audit(
            db,
            principal.actor,
            "security.prompt_injection_flagged",
            "flagged",
            conv.id,
            {"snippet": redact_text(text[:160])},
        )

    # If conversation is already handed off to human operator, forward message without AI interference.
    if conv.status == "handed_off":
        ho = handoffs.open_handoff_for(db, conv.id)
        ticket_note = f" (tiket `{ho.id}`)" if ho else ""
        latency_ms = int((time.perf_counter() - started) * 1000)
        reply = Message(
            conversation_id=conv.id,
            role="assistant",
            content_redacted=(
                f"Pesan Anda telah diteruskan ke petugas customer service{ticket_note}. "
                "Mohon menunggu balasan operator kami."
            ),
            latency_ms=latency_ms,
        )
        db.add(reply)
        db.flush()
        return _build_response(conv, reply, [], None, ho)

    # Build history window for the LLM
    s = get_settings()
    history_rows = list(
        db.execute(
            select(Message)
            .where(Message.conversation_id == conv.id, Message.role.in_(["user", "assistant"]))
            .order_by(Message.created_at.desc())
            .limit(s.llm_history_messages)
        ).scalars()
    )[::-1]
    llm_messages: list[LLMMessage] = []
    for idx, row in enumerate(history_rows):
        # Pass the raw (unredacted) current turn message in-memory so addresses/emails aren't mangled mid-turn,
        # while stored DB logs remain redacted.
        content = text if (idx == len(history_rows) - 1 and row.id == user_msg.id) else row.content_redacted
        llm_messages.append(LLMMessage(role=row.role, content=content))

    ctx = ToolContext(db=db, principal=principal, conversation=conv)
    tool_Specs = get_tool_specs()
    outcomes: list[ToolOutcome] = []
    reply_text = ""

    try:
        provider = get_provider()
        system_prompt = get_system_prompt(lang)
        for _ in range(s.llm_max_tool_iterations):
            resp = provider.generate(system_prompt, llm_messages, tool_Specs)
            if not resp.tool_calls:
                reply_text = resp.text
                break
            llm_messages.append(
                LLMMessage(role="assistant", content=resp.text, tool_calls=resp.tool_calls, raw=resp.raw)
            )
            for tc in resp.tool_calls:
                outcome = execute_tool(ctx, tc.name, tc.args)
                outcomes.append(outcome)
                _update_counters_from_outcome(conv, outcome)
                llm_messages.append(
                    LLMMessage(role="tool", tool_call_id=tc.id, name=tc.name, result=outcome.payload)
                )
        else:
            reply_text = (
                "Mohon maaf, permintaan ini memerlukan terlalu banyak langkah otomatis sehingga belum dapat saya "
                "selesaikan sekarang. Silakan perjelas permintaan Anda atau hubungi customer service."
            )
    except LLMError as exc:
        conv.consecutive_tool_failures += 1
        record_audit(db, principal.actor, "llm.error", "error", conv.id, {"error": str(exc)[:200]})
        reply_text = (
            "Mohon maaf, layanan AI sedang mengalami gangguan sementara sehingga saya belum dapat menyelesaikan "
            "permintaan Anda. Tidak ada perubahan data yang dilakukan."
        )

    # Track clarification count when no tools were invoked
    if not outcomes:
        if GREETING_PATTERNS.search(text) or INJECTION_PATTERNS.search(text):
            pass
        else:
            conv.clarification_count += 1

    # Deterministic PRD 8.1 mandatory human handoff guardrails
    reply_text = _enforce_mandatory_handoffs(ctx, text, outcomes, reply_text)

    # Honest outcome guardrail (AT-08): never claim order created if no order was committed
    if any(o.status in ("timeout", "error") for o in outcomes) and not reply_text:
        reply_text = (
            "Mohon maaf, terjadi kendala saat memproses permintaan Anda sehingga tindakan belum dapat diselesaikan."
        )
    if not reply_text:
        reply_text = "Ada lagi yang dapat saya bantu?"

    latency_ms = int((time.perf_counter() - started) * 1000)
    reply_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content_redacted=redact_text(reply_text),
        latency_ms=latency_ms,
    )
    db.add(reply_msg)
    conv.updated_at = utcnow()
    db.flush()

    pending = ctx.staged_action or active_pending_action(db, conv.id)
    ho = ctx.created_handoff or handoffs.open_handoff_for(db, conv.id)
    return _build_response(conv, reply_msg, outcomes, pending, ho)


def _update_counters_from_outcome(conv: Conversation, outcome: ToolOutcome) -> None:
    if outcome.status == "success":
        conv.consecutive_tool_failures = 0
        conv.clarification_count = 0
    elif outcome.status in ("timeout", "error"):
        conv.consecutive_tool_failures += 1
    elif outcome.status == "denied":
        conv.denied_access_count += 1


def _enforce_mandatory_handoffs(
    ctx: ToolContext,
    user_text: str,
    outcomes: list[ToolOutcome],
    reply_text: str,
) -> str:
    conv = ctx.conversation
    s = get_settings()
    if conv.status == "handed_off" or any(o.tool_name == "human_handoff" and o.status == "success" for o in outcomes):
        return reply_text

    auto_reason: Optional[str] = None
    if HIGH_RISK_PATTERNS.search(user_text):
        auto_reason = "Permintaan berisiko tinggi / di luar cakupan otomatis (refund/pembayaran/data sensitif)"
    elif HANDOFF_PATTERNS.search(user_text):
        auto_reason = "Pelanggan meminta berbicara dengan operator manusia"
    elif conv.consecutive_tool_failures >= s.max_consecutive_tool_failures:
        auto_reason = "Kegagalan tool/layanan berulang (auto-eskalasi)"
    elif conv.denied_access_count >= 2:
        auto_reason = "Kepemilikan data tidak dapat diverifikasi berulang kali"
    elif conv.clarification_count > s.max_clarification_attempts:
        auto_reason = "Kebutuhan pelanggan belum dapat dipahami setelah dua kali klarifikasi"

    if auto_reason:
        outcome = execute_tool(
            ctx,
            "human_handoff",
            {"reason": auto_reason, "summary": f"Eskalasi otomatis kebijakan keamanan. Pesan terakhir: {user_text[:250]}"},
        )
        outcomes.append(outcome)
        if outcome.status == "success":
            tid = outcome.payload["data"]["ticket_id"]
            prefix = f"{reply_text}\n\n" if reply_text and conv.consecutive_tool_failures > 0 else ""
            return (
                f"{prefix}Untuk memastikan penanganan yang aman dan akurat, percakapan ini telah saya alihkan ke "
                f"customer service manusia dengan nomor tiket **`{tid}`** ({auto_reason}). "
                "Petugas kami telah menerima ringkasan percakapan dan akan segera membantu Anda."
            )
    return reply_text


def decide_pending_action(
    db: Session,
    principal: Principal,
    action_id: str,
    decision: str,
    *,
    record_user_msg: bool = True,
) -> dict:
    started = time.perf_counter()
    act = db.get(PendingAction, action_id)
    if act is None:
        raise NotFoundError("Permintaan konfirmasi tidak ditemukan.", code="ACTION_NOT_FOUND")
    if not principal.is_staff and act.customer_id != principal.customer_id:
        raise ForbiddenError("Anda tidak berhak menyetujui tindakan ini.", code="ACTION_ACCESS_DENIED")

    conv = db.get(Conversation, act.conversation_id)
    if decision not in ("approve", "reject"):
        raise ValidationFailed("Keputusan harus 'approve' atau 'reject'.", code="INVALID_DECISION")

    # Idempotent handling if user clicks approve twice
    if act.status == "approved" and decision == "approve" and act.order_id:
        existing_order = db.get(orders.Order, act.order_id)
        msg = Message(
            conversation_id=conv.id,
            role="assistant",
            content_redacted=f"Pesanan **`{act.order_id}`** sudah tercatat sebelumnya (tidak dibuat ganda).",
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        db.add(msg)
        db.flush()
        return _build_response(conv, msg, [], None, handoffs.open_handoff_for(db, conv.id), existing_order)

    if act.status != "pending":
        raise ConflictError(f"Tindakan ini sudah berstatus '{act.status}'.", code="ACTION_NOT_PENDING")

    if ensure_aware(act.expires_at) <= utcnow():
        act.status = "expired"
        act.decided_at = utcnow()
        db.flush()
        raise ConflictError("Waktu konfirmasi telah kedaluwarsa. Silakan minta ringkasan pesanan baru.", code="ACTION_EXPIRED")

    if record_user_msg:
        label = "Setuju, buat pesanan." if decision == "approve" else "Batalkan pesanan."
        db.add(Message(conversation_id=conv.id, role="user", content_redacted=label))

    outcomes: list[ToolOutcome] = []

    if decision == "reject":
        act.status = "rejected"
        act.decided_at = utcnow()
        record_audit(db, principal.actor, "order.confirmation_rejected", "rejected", act.id, {"conversation_id": conv.id})
        reply = Message(
            conversation_id=conv.id,
            role="assistant",
            content_redacted="Baik, ringkasan pesanan telah dibatalkan. Tidak ada pesanan yang dibuat.",
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        db.add(reply)
        conv.updated_at = utcnow()
        db.flush()
        return _build_response(conv, reply, [], None, handoffs.open_handoff_for(db, conv.id))

    # decision == "approve": commit order atomically with idempotency key & stock re-validation
    t0 = time.perf_counter()
    try:
        order, created_now = orders.create_order(
            db,
            actor=principal.actor,
            customer_id=act.customer_id,
            items=act.payload["items"],
            address=act.payload["address"],
            idempotency_key=act.idempotency_key,
            source="agent",
            pending_action_id=act.id,
        )
    except DomainError as exc:
        dur = int((time.perf_counter() - t0) * 1000)
        act.status = "failed"
        act.decided_at = utcnow()
        db.add(
            ToolExecution(
                conversation_id=conv.id,
                tool_name="create_order",
                status="error",
                duration_ms=dur,
                error_code=exc.code,
                input_redacted={"action_id": act.id},
            )
        )
        outcomes.append(
            ToolOutcome("create_order", "Membuat pesanan…", "error", dur, {"ok": False, "message": exc.message}, exc.code)
        )
        reply = Message(
            conversation_id=conv.id,
            role="assistant",
            content_redacted=f"Mohon maaf, pesanan belum dapat dibuat: {exc.message}",
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        db.add(reply)
        db.flush()
        return _build_response(conv, reply, outcomes, None, handoffs.open_handoff_for(db, conv.id))

    dur = int((time.perf_counter() - t0) * 1000)
    act.status = "approved"
    act.order_id = order.id
    act.decided_at = utcnow()

    db.add(
        ToolExecution(
            conversation_id=conv.id,
            tool_name="create_order",
            status="success",
            duration_ms=dur,
            error_code=None,
            input_redacted={"action_id": act.id, "order_id": order.id},
        )
    )
    outcomes.append(
        ToolOutcome("create_order", "Membuat pesanan…", "success", dur, {"ok": True, "order_id": order.id})
    )

    if created_now:
        emit_event(
            db,
            "order.created",
            {"order_id": order.id, "status": order.status, "total_amount": order.total_amount, "currency": "IDR"},
        )
        t1 = time.perf_counter()
        ntf, _ = notifications.send_notification(
            db,
            actor=principal.actor,
            customer_id=act.customer_id,
            template="order_created",
            event_id=order.id,
        )
        ntf_dur = int((time.perf_counter() - t1) * 1000)
        db.add(
            ToolExecution(
                conversation_id=conv.id,
                tool_name="send_notification",
                status="success",
                duration_ms=ntf_dur,
                error_code=None,
                input_redacted={"template": "order_created", "event_id": order.id},
            )
        )
        outcomes.append(
            ToolOutcome("send_notification", "Mengirim notifikasi…", "success", ntf_dur, {"ok": True, "data": ntf})
        )

    reply = Message(
        conversation_id=conv.id,
        role="assistant",
        content_redacted=(
            f"Pesanan Anda telah berhasil dibuat!\n"
            f"- **Nomor Pesanan:** `{order.id}`\n"
            f"- **Status:** Pesanan diterima (`{order.status}`)\n"
            f"- **Total:** {_rupiah(order.total_amount)}\n"
            f"- **Alamat:** {order.address}\n"
            f"- **Estimasi tiba:** {order.estimated_delivery.isoformat() if order.estimated_delivery else '-'}\n\n"
            "Notifikasi konfirmasi dan event sistem telah dikirim."
        ),
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
    db.add(reply)
    conv.updated_at = utcnow()
    db.flush()
    return _build_response(conv, reply, outcomes, None, handoffs.open_handoff_for(db, conv.id))


def _build_response(
    conv: Conversation,
    reply: Message,
    outcomes: list[ToolOutcome],
    pending: Optional[PendingAction],
    ho: Optional[Handoff],
    _unused_order=None,
) -> dict:
    from app.errors import request_id_ctx

    return {
        "conversation_id": conv.id,
        "conversation_status": conv.status,
        "reply": message_to_dict(reply),
        "tool_events": [
            {
                "tool_name": o.tool_name,
                "label": o.label,
                "status": o.status,
                "duration_ms": o.duration_ms,
                "error_code": o.error_code,
            }
            for o in outcomes
        ],
        "pending_action": pending_to_dict(pending),
        "handoff": handoffs.handoff_to_dict(ho) if ho else None,
        "request_id": request_id_ctx.get(),
    }
