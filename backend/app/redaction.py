"""PII redaction helpers used for logs, audit trails and stored messages."""
from __future__ import annotations

import re
from typing import Any

EMAIL_RE = re.compile(r"([A-Za-z0-9._%+-])([A-Za-z0-9._%+-]*)(@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")
PHONE_RE = re.compile(r"(?<!\w)(\+?62|0)(\d[\d\s-]{6,13})(\d{3})(?!\w)")
CARD_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")

SENSITIVE_KEYS = {"password", "token", "access_token", "secret", "api_key", "authorization", "signature"}


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if not domain:
        return "***"
    return f"{local[:1]}{'*' * max(len(local) - 1, 2)}@{domain}"


def redact_text(text: str) -> str:
    if not text:
        return text
    text = CARD_RE.sub("[REDACTED_NUMBER]", text)
    text = EMAIL_RE.sub(lambda m: f"{m.group(1)}***{m.group(3)}", text)
    text = PHONE_RE.sub(lambda m: f"{m.group(1)}******{m.group(3)}", text)
    return text


def redact(value: Any) -> Any:
    """Recursively redact dicts/lists/strings; drop secret-like keys."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if str(k).lower() in SENSITIVE_KEYS:
                out[k] = "[REDACTED]"
            else:
                out[k] = redact(v)
        return out
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return redact_text(value)
    return value
