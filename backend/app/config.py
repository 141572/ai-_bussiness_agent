"""Application configuration loaded from environment variables (12-factor)."""
from __future__ import annotations

from functools import lru_cache
from typing import Annotated, List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AI Agent Business Automation"
    app_version: str = "1.0.0"
    environment: str = "development"
    demo_mode: bool = True
    auto_seed_on_startup: bool = True

    database_url: str = "postgresql+psycopg://agent:agent@localhost:5432/agent_db"

    # Secrets — must come from the environment, never from source code.
    app_secret: str = Field(default="dev-insecure-change-me", min_length=8)
    webhook_signing_secret: str = Field(default="dev-webhook-secret-change-me", min_length=8)
    access_token_ttl_minutes: int = 12 * 60

    # LLM
    llm_provider: str = "mock"  # mock | gemini
    llm_api_key: str = ""
    llm_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: float = 30.0
    llm_max_tool_iterations: int = 5
    llm_history_messages: int = 20

    # Tools / agent policy
    tool_timeout_seconds: float = 8.0
    pending_action_ttl_minutes: int = 15
    max_clarification_attempts: int = 2
    max_consecutive_tool_failures: int = 2

    # Webhooks
    webhook_max_attempts: int = 5
    webhook_backoff_base_seconds: float = 2.0
    webhook_timeout_seconds: float = 5.0
    webhook_replay_window_seconds: int = 300
    webhook_worker_poll_seconds: float = 2.0
    run_webhook_worker_inprocess: bool = True
    demo_webhook_url: str = "http://localhost:8000/api/v1/webhooks/receiver/demo"

    # HTTP
    allowed_origins: Annotated[List[str], NoDecode] = ["http://localhost:5173"]
    rate_limit_chat_per_minute: int = 30
    rate_limit_api_per_minute: int = 120

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, v):  # accept comma-separated env var
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                import json

                return json.loads(v)
            return [o.strip() for o in v.split(",") if o.strip()]
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
