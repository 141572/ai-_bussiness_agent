"""Operational metrics calculation for the admin dashboard (PRD FR-09 & Section 9.1)."""
from __future__ import annotations

import math
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Conversation, Handoff, Message, Order, ToolExecution, WebhookDelivery


def _percentile(sorted_vals: list[int], pct: float) -> int:
    if not sorted_vals:
        return 0
    idx = max(0, min(len(sorted_vals) - 1, math.ceil(pct * len(sorted_vals)) - 1))
    return int(sorted_vals[idx])


def compute_metrics(db: Session) -> dict:
    conv_rows = list(db.execute(select(Conversation.status, func.count(Conversation.id)).group_by(Conversation.status)).all())
    conv_by_status = {status: int(cnt) for status, cnt in conv_rows}
    conversations_total = sum(conv_by_status.values())
    conversations_active = conv_by_status.get("active", 0)
    conversations_handed_off = conv_by_status.get("handed_off", 0)

    messages_total = int(db.execute(select(func.count(Message.id))).scalar() or 0)

    # Tool executions
    tex_rows = list(db.execute(select(ToolExecution.tool_name, ToolExecution.status, ToolExecution.duration_ms)).all())
    tool_calls_total = len(tex_rows)
    tool_calls_success = sum(1 for _, st, _ in tex_rows if st == "success")
    tool_calls_error = tool_calls_total - tool_calls_success
    tool_success_rate = round(tool_calls_success / tool_calls_total, 4) if tool_calls_total else 1.0

    grouped: dict[str, list[tuple[str, int]]] = {}
    for tname, st, dur in tex_rows:
        grouped.setdefault(tname, []).append((st, int(dur or 0)))

    tool_by_name = []
    for tname in sorted(grouped):
        entries = grouped[tname]
        durs = sorted(d for _, d in entries)
        succ = sum(1 for st, _ in entries if st == "success")
        tot = len(entries)
        tool_by_name.append(
            {
                "tool_name": tname,
                "total": tot,
                "success": succ,
                "error": tot - succ,
                "avg_ms": round(sum(durs) / tot, 1) if tot else 0.0,
                "p95_ms": _percentile(durs, 0.95),
            }
        )

    # Handoffs
    handoffs_total = int(db.execute(select(func.count(Handoff.id))).scalar() or 0)
    handoffs_open = int(db.execute(select(func.count(Handoff.id)).where(Handoff.status != "resolved")).scalar() or 0)
    convs_with_handoff = int(db.execute(select(func.count(func.distinct(Handoff.conversation_id)))).scalar() or 0)
    handoff_rate = round(convs_with_handoff / conversations_total, 4) if conversations_total else 0.0

    # Assistant response latencies
    latencies = sorted(
        int(x)
        for x in db.execute(select(Message.latency_ms).where(Message.role == "assistant", Message.latency_ms.is_not(None))).scalars()
        if x is not None
    )
    p50 = _percentile(latencies, 0.50)
    p95 = _percentile(latencies, 0.95)

    # Confirmation compliance: agent orders with valid pending_action_id / total agent orders
    agent_orders = list(db.execute(select(Order.pending_action_id).where(Order.source == "agent")).scalars())
    orders_created_via_agent = len(agent_orders)
    confirmation_compliance: Optional[float] = (
        round(sum(1 for pid in agent_orders if pid) / orders_created_via_agent, 4)
        if orders_created_via_agent
        else None
    )

    # Webhooks
    wh_rows = list(
        db.execute(select(WebhookDelivery.status, func.count(WebhookDelivery.id)).group_by(WebhookDelivery.status)).all()
    )
    wh_map = {st: int(cnt) for st, cnt in wh_rows}
    wh_total = sum(wh_map.values())
    wh_success = wh_map.get("success", 0)
    wh_rate: Optional[float] = round(wh_success / wh_total, 4) if wh_total else None

    return {
        "conversations_total": conversations_total,
        "conversations_active": conversations_active,
        "conversations_handed_off": conversations_handed_off,
        "messages_total": messages_total,
        "tool_calls_total": tool_calls_total,
        "tool_calls_success": tool_calls_success,
        "tool_calls_error": tool_calls_error,
        "tool_success_rate": tool_success_rate,
        "tool_by_name": tool_by_name,
        "handoffs_total": handoffs_total,
        "handoffs_open": handoffs_open,
        "handoff_rate": handoff_rate,
        "response_latency_p50_ms": p50,
        "response_latency_p95_ms": p95,
        "orders_created_via_agent": orders_created_via_agent,
        "confirmation_compliance": confirmation_compliance,
        "webhook": {
            "total": wh_total,
            "success": wh_success,
            "pending": wh_map.get("pending", 0),
            "retrying": wh_map.get("retrying", 0),
            "dead": wh_map.get("dead", 0),
            "success_rate": wh_rate,
        },
    }
