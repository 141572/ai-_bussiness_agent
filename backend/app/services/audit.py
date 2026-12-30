"""Audit trail: who did what, to which resource, with what outcome (secrets/PII redacted)."""
from __future__ import annotations

import logging
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.errors import request_id_ctx
from app.models import AuditLog
from app.redaction import redact

log = logging.getLogger("audit")


def record_audit(
    db: Session,
    actor: str,
    action: str,
    outcome: str,
    resource_id: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        actor=actor,
        action=action,
        resource_id=resource_id,
        outcome=outcome,
        request_id=request_id_ctx.get(),
        metadata_redacted=redact(metadata or {}),
    )
    db.add(entry)
    db.flush()
    log.info("audit", extra={"actor": actor, "action": action, "resource_id": resource_id, "outcome": outcome})
    return entry
