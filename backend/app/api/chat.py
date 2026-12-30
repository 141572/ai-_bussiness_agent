"""Conversational AI, confirmation gate, and customer handoff endpoints."""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent import orchestrator
from app.config import get_settings
from app.db import SessionLocal, get_db
from app.errors import ForbiddenError, NotFoundError
from app.models import Conversation, Message, ensure_aware
from app.rate_limit import rate_limit_chat
from app.security import Principal, get_current_principal
from app.services import handoffs, webhooks

router = APIRouter(tags=["chat"])


def _kick_webhooks_async() -> None:
    if not get_settings().run_webhook_worker_inprocess:
        return
    with SessionLocal() as db:
        webhooks.process_due_deliveries(db, limit=10)


class ChatMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: Optional[str] = Field(default=None, max_length=60)
    message: str = Field(..., min_length=1, max_length=4000)
    lang: Literal["id", "en"] = "id"


class ConfirmationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]


class CreateHandoffRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    conversation_id: str = Field(..., min_length=3, max_length=60)
    reason: str = Field(..., min_length=3, max_length=255)
    summary: Optional[str] = Field(default=None, max_length=2000)


@router.post("/chat/messages", dependencies=[Depends(rate_limit_chat)])
def post_chat_message(
    body: ChatMessageRequest,
    bg: BackgroundTasks,
    p: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    res = orchestrator.handle_user_message(db, p, body.message, body.conversation_id, lang=body.lang)
    db.commit()
    bg.add_task(_kick_webhooks_async)
    return res


@router.post("/chat/confirmations/{action_id}", dependencies=[Depends(rate_limit_chat)])
def post_confirmation(
    action_id: str,
    body: ConfirmationRequest,
    bg: BackgroundTasks,
    p: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    res = orchestrator.decide_pending_action(db, p, action_id, body.decision)
    db.commit()
    bg.add_task(_kick_webhooks_async)
    return res


@router.get("/chat/conversations")
def list_my_conversations(
    p: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> list[dict]:
    convs = list(
        db.execute(
            select(Conversation)
            .where(Conversation.user_id == p.user_id)
            .order_by(Conversation.updated_at.desc())
            .limit(50)
        ).scalars()
    )
    out = []
    for c in convs:
        last = db.execute(
            select(Message.content_redacted)
            .where(Message.conversation_id == c.id)
            .order_by(Message.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        out.append(
            {
                "id": c.id,
                "status": c.status,
                "created_at": ensure_aware(c.created_at).isoformat(),
                "updated_at": ensure_aware(c.updated_at).isoformat(),
                "last_message": (last[:120] if last else None),
            }
        )
    return out


@router.get("/chat/conversations/{conversation_id}/messages")
def get_conversation_messages(
    conversation_id: str,
    p: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError("Percakapan tidak ditemukan.", code="CONVERSATION_NOT_FOUND")
    if not p.is_staff and conv.user_id != p.user_id:
        raise ForbiddenError("Anda tidak memiliki akses ke percakapan ini.", code="CONVERSATION_ACCESS_DENIED")

    msgs = list(
        db.execute(
            select(Message).where(Message.conversation_id == conv.id).order_by(Message.created_at.asc())
        ).scalars()
    )
    pending = orchestrator.active_pending_action(db, conv.id)
    ho = handoffs.open_handoff_for(db, conv.id)
    db.commit()
    return {
        "conversation_id": conv.id,
        "status": conv.status,
        "messages": [orchestrator.message_to_dict(m) for m in msgs],
        "pending_action": orchestrator.pending_to_dict(pending),
        "handoff": handoffs.handoff_to_dict(ho) if ho else None,
    }


@router.post("/handoffs", dependencies=[Depends(rate_limit_chat)])
def post_handoff(
    body: CreateHandoffRequest,
    bg: BackgroundTasks,
    p: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    conv = db.get(Conversation, body.conversation_id)
    if conv is None:
        raise NotFoundError("Percakapan tidak ditemukan.", code="CONVERSATION_NOT_FOUND")
    if not p.is_staff and conv.user_id != p.user_id:
        raise ForbiddenError("Anda tidak memiliki akses ke percakapan ini.", code="CONVERSATION_ACCESS_DENIED")

    ho, created = handoffs.create_handoff(
        db, actor=p.actor, conversation=conv, reason=body.reason, summary=body.summary
    )
    if created:
        db.add(
            Message(
                conversation_id=conv.id,
                role="system",
                content_redacted=f"Permintaan bantuan operator dibuat (tiket {ho.id}). Petugas kami akan segera bergabung.",
            )
        )
    db.commit()
    bg.add_task(_kick_webhooks_async)
    return handoffs.handoff_to_dict(ho)
