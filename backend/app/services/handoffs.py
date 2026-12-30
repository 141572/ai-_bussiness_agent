"""Human handoff: escalation tickets, operator take-over, notes and replies."""
from __future__ import annotations

import secrets
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import ConflictError, NotFoundError, ValidationFailed
from app.models import Conversation, Customer, Handoff, Message, ensure_aware, utcnow
from app.redaction import redact_text
from app.services.audit import record_audit
from app.services.webhooks import emit_event


def _iso(v):
    return ensure_aware(v).isoformat() if v else None


def build_summary(db: Session, conversation_id: str, max_messages: int = 8) -> str:
    msgs = list(
        db.execute(
            select(Message).where(Message.conversation_id == conversation_id).order_by(Message.created_at.desc()).limit(max_messages)
        ).scalars()
    )[::-1]
    lines = [f"{'Pelanggan' if m.role == 'user' else m.role.capitalize()}: {m.content_redacted[:200]}" for m in msgs]
    return "\n".join(lines) or "(belum ada pesan)"


def open_handoff_for(db: Session, conversation_id: str) -> Optional[Handoff]:
    return db.execute(
        select(Handoff).where(Handoff.conversation_id == conversation_id, Handoff.status != "resolved").order_by(Handoff.created_at.desc())
    ).scalars().first()


def create_handoff(db: Session, *, actor: str, conversation: Conversation, reason: str, summary: Optional[str] = None) -> tuple[Handoff, bool]:
    """Idempotent per conversation: returns the existing open ticket if one exists."""
    reason = (reason or "").strip()[:255]
    if not reason:
        raise ValidationFailed("Alasan handoff wajib diisi.", code="HANDOFF_REASON_REQUIRED")
    existing = open_handoff_for(db, conversation.id)
    if existing:
        return existing, False
    auto_summary = build_summary(db, conversation.id)
    full_summary = redact_text(((summary or "").strip() + "\n\nTranskrip terakhir:\n" + auto_summary).strip())
    h = Handoff(
        id=f"HO-{secrets.token_hex(3).upper()}",
        conversation_id=conversation.id,
        customer_id=conversation.customer_id,
        reason=reason,
        summary=full_summary[:4000],
        status="open",
        notes=[],
    )
    db.add(h)
    conversation.status = "handed_off"
    db.flush()
    record_audit(db, actor, "handoff.create", "success", h.id, {"conversation_id": conversation.id, "reason": reason})
    emit_event(db, "handoff.created", {"ticket_id": h.id, "conversation_id": conversation.id, "reason": reason})
    return h, True


def handoff_to_dict(h: Handoff, db: Optional[Session] = None, detail: bool = False) -> dict:
    d = {
        "ticket_id": h.id,
        "status": h.status,
        "reason": h.reason,
        "summary": h.summary,
        "created_at": _iso(h.created_at),
    }
    if detail:
        cust = db.get(Customer, h.customer_id) if (db and h.customer_id) else None
        d.update({
            "id": h.id,
            "conversation_id": h.conversation_id,
            "customer_name": cust.name if cust else None,
            "assigned_to": h.assigned_to,
            "notes": h.notes or [],
            "updated_at": _iso(h.updated_at),
            "resolved_at": _iso(h.resolved_at),
        })
    return d


def get_handoff(db: Session, handoff_id: str) -> Handoff:
    h = db.get(Handoff, handoff_id)
    if h is None:
        raise NotFoundError("Tiket handoff tidak ditemukan.", code="HANDOFF_NOT_FOUND")
    return h


def assign(db: Session, h: Handoff, operator_email: str, actor: str) -> Handoff:
    if h.status == "resolved":
        raise ConflictError("Tiket sudah diselesaikan.", code="HANDOFF_RESOLVED")
    h.assigned_to = operator_email
    h.status = "assigned"
    h.updated_at = utcnow()
    db.add(Message(conversation_id=h.conversation_id, role="system", content_redacted=f"Customer service ({operator_email.split('@')[0]}) telah bergabung dalam percakapan."))
    record_audit(db, actor, "handoff.assign", "success", h.id, {"assigned_to": operator_email})
    db.flush()
    return h


def add_note(db: Session, h: Handoff, author: str, note: str, actor: str) -> Handoff:
    note = (note or "").strip()
    if not note:
        raise ValidationFailed("Catatan tidak boleh kosong.", code="EMPTY_NOTE")
    h.notes = [*(h.notes or []), {"author": author, "note": redact_text(note[:2000]), "created_at": utcnow().isoformat()}]
    h.updated_at = utcnow()
    record_audit(db, actor, "handoff.note", "success", h.id, {})
    db.flush()
    return h


def operator_reply(db: Session, h: Handoff, operator_email: str, text: str, actor: str) -> Message:
    text = (text or "").strip()
    if not text:
        raise ValidationFailed("Pesan tidak boleh kosong.", code="EMPTY_MESSAGE")
    if h.status == "resolved":
        raise ConflictError("Tiket sudah diselesaikan.", code="HANDOFF_RESOLVED")
    if h.status == "open":
        assign(db, h, operator_email, actor)
    m = Message(conversation_id=h.conversation_id, role="operator", content_redacted=redact_text(text[:4000]))
    db.add(m)
    db.flush()
    conv = db.get(Conversation, h.conversation_id)
    conv.updated_at = utcnow()
    record_audit(db, actor, "handoff.reply", "success", h.id, {"message_id": m.id})
    db.flush()
    return m


def resolve(db: Session, h: Handoff, actor: str) -> Handoff:
    if h.status == "resolved":
        return h
    h.status = "resolved"
    h.resolved_at = utcnow()
    h.updated_at = utcnow()
    conv = db.get(Conversation, h.conversation_id)
    conv.status = "active"
    conv.clarification_count = 0
    conv.consecutive_tool_failures = 0
    conv.denied_access_count = 0
    db.add(Message(conversation_id=conv.id, role="system", content_redacted="Tiket telah diselesaikan. Percakapan kembali dilayani AI agent."))
    record_audit(db, actor, "handoff.resolve", "success", h.id, {})
    emit_event(db, "handoff.resolved", {"ticket_id": h.id, "conversation_id": conv.id})
    db.flush()
    return h
