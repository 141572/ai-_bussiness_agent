"""Sliding-window in-memory rate limiter (protect chat & tool endpoints against abuse)."""
from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import Depends, Request

from app.config import get_settings
from app.errors import RateLimited
from app.security import Principal, get_current_principal


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check(self, key: str, limit: int, window_seconds: float = 60.0) -> None:
        if limit <= 0:
            return
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets.setdefault(key, deque())
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                raise RateLimited("Terlalu banyak permintaan. Silakan tunggu sebentar sebelum mencoba lagi.")
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


limiter = SlidingWindowLimiter()


def rate_limit_chat(request: Request, principal: Principal = Depends(get_current_principal)) -> None:
    limiter.check(f"chat:{principal.user_id}", get_settings().rate_limit_chat_per_minute)


def rate_limit_api(request: Request) -> None:
    host = request.client.host if request.client else "local"
    limiter.check(f"api:{host}", get_settings().rate_limit_api_per_minute)
