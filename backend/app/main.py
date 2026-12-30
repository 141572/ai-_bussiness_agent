"""FastAPI application entrypoint: middleware, exception safety, health check, and API v1 routes."""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import admin, auth, business, chat
from app.config import get_settings
from app.db import SessionLocal, get_engine
from app.errors import DomainError, request_id_ctx
from app.logging_config import configure_logging
from app.seed import init_and_seed
from app.services.webhooks import process_due_deliveries

log = logging.getLogger("http")


async def _inprocess_webhook_loop(poll_seconds: float) -> None:
    while True:
        await asyncio.sleep(poll_seconds)
        try:
            def _tick() -> None:
                with SessionLocal() as db:
                    process_due_deliveries(db, limit=15)

            await asyncio.to_thread(_tick)
        except Exception as exc:
            log.warning("webhook_loop_error", extra={"error": type(exc).__name__})


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    s = get_settings()
    if s.auto_seed_on_startup:
        init_and_seed()
    else:
        get_engine()

    worker_task = None
    if s.run_webhook_worker_inprocess:
        worker_task = asyncio.create_task(_inprocess_webhook_loop(s.webhook_worker_poll_seconds))
    try:
        yield
    finally:
        if worker_task:
            worker_task.cancel()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title=s.app_name,
        version=s.app_version,
        description="Conversational AI Agent for customer service & controlled business actions (CRM, Orders, Webhooks, Human Handoff).",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_id_and_access_log(request: Request, call_next):
        incoming = request.headers.get("X-Request-ID", "").strip()
        rid = incoming if (incoming and len(incoming) <= 64) else f"req_{uuid.uuid4().hex[:12]}"
        token = request_id_ctx.set(rid)
        t0 = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            dur_ms = int((time.perf_counter() - t0) * 1000)
            log.info(
                "http_request",
                extra={"method": request.method, "path": request.url.path, "duration_ms": dur_ms},
            )
            request_id_ctx.reset(token)
        response.headers["X-Request-ID"] = rid
        return response

    @app.exception_handler(DomainError)
    async def handle_domain_error(_: Request, exc: DomainError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": {"code": exc.code, "message": exc.message}},
            headers={"X-Request-ID": request_id_ctx.get()},
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError):
        fields = [str(e["loc"][-1]) for e in exc.errors() if e.get("loc")]
        suffix = f" ({', '.join(fields[:4])})" if fields else ""
        return JSONResponse(
            status_code=422,
            content={"detail": {"code": "VALIDATION_ERROR", "message": f"Data permintaan tidak valid{suffix}."}},
            headers={"X-Request-ID": request_id_ctx.get()},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_: Request, exc: Exception):
        log.error("unhandled_exception", extra={"error_type": type(exc).__name__})
        return JSONResponse(
            status_code=500,
            content={"detail": {"code": "INTERNAL_ERROR", "message": "Terjadi gangguan internal pada server."}},
            headers={"X-Request-ID": request_id_ctx.get()},
        )

    @app.get("/health", tags=["ops"])
    def health() -> JSONResponse:
        cfg = get_settings()
        db_ok = True
        try:
            with SessionLocal() as db:
                db.execute(text("SELECT 1"))
        except Exception:
            db_ok = False
        body = {
            "status": "ok" if db_ok else "degraded",
            "database": "ok" if db_ok else "error",
            "llm_provider": cfg.llm_provider,
            "version": cfg.app_version,
        }
        return JSONResponse(status_code=200 if db_ok else 503, content=body)

    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(chat.router, prefix="/api/v1")
    app.include_router(business.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    return app


app = create_app()
