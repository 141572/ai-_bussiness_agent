"""Shared pytest fixtures: isolated SQLite database per test module/function with demo seed data."""
from __future__ import annotations

import os
from collections.abc import Iterator

# Configure safe test environment before importing app modules
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["APP_SECRET"] = "test-only-jwt-secret-key-32bytes!"
os.environ["WEBHOOK_SIGNING_SECRET"] = "test-only-webhook-hmac-secret-key!"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["RUN_WEBHOOK_WORKER_INPROCESS"] = "false"
os.environ["AUTO_SEED_ON_STARTUP"] = "false"

import pytest
from fastapi.testclient import TestClient

from app.agent.llm import set_provider
from app.agent.tools import set_tool_hook
from app.config import get_settings
from app.db import Base, SessionLocal, configure_engine
from app.main import create_app
from app.rate_limit import limiter
from app.seed import seed_demo_data


@pytest.fixture()
def client(tmp_path) -> Iterator[TestClient]:
    get_settings.cache_clear()
    db_file = tmp_path / "test_agent.db"
    engine = configure_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_demo_data(db)

    limiter.reset()
    set_provider(None)
    set_tool_hook(None)

    app = create_app()
    with TestClient(app, base_url="http://localhost:8000") as c:
        yield c

    set_provider(None)
    set_tool_hook(None)
    limiter.reset()
    engine.dispose()


def auth_headers(client: TestClient, email: str, password: str = "demo1234") -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
