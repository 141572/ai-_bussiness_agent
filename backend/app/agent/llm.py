"""Provider-agnostic LLM adapter interface + Gemini implementation.

The rest of the system only depends on `LLMProvider.generate()`; swapping providers means
adding one adapter class here.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol

from app.config import Settings, get_settings

log = logging.getLogger("llm")


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict  # JSON schema (object)


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class LLMMessage:
    role: str  # user | assistant | tool
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: Optional[str] = None
    name: Optional[str] = None  # tool name for role=tool
    result: Optional[dict] = None  # structured tool result for role=tool
    raw: Any = None  # provider-native message (e.g. Gemini Content with thought signatures)


@dataclass
class LLMResponse:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    raw: Any = None
    usage: dict = field(default_factory=dict)


class LLMError(Exception):
    pass


class LLMProvider(Protocol):
    name: str

    def generate(self, system: str, messages: list[LLMMessage], tools: list[ToolSpec]) -> LLMResponse: ...


class GeminiProvider:
    """Google Gemini via the official `google-genai` SDK with manual function calling."""

    name = "gemini"

    def __init__(self, settings: Settings):
        if not settings.llm_api_key:
            raise LLMError("LLM_API_KEY wajib diisi untuk provider gemini.")
        from google import genai
        from google.genai import types

        self._types = types
        self._model = settings.llm_model
        self._client = genai.Client(
            api_key=settings.llm_api_key,
            http_options=types.HttpOptions(timeout=int(settings.llm_timeout_seconds * 1000)),
        )

    def _contents(self, messages: list[LLMMessage]) -> list:
        t = self._types
        contents: list = []
        pending_responses: list = []

        def flush_tool_responses():
            if pending_responses:
                contents.append(t.Content(role="user", parts=list(pending_responses)))
                pending_responses.clear()

        for m in messages:
            if m.role == "tool":
                pending_responses.append(t.Part.from_function_response(name=m.name or "tool", response=m.result or {}))
                continue
            flush_tool_responses()
            if m.role == "user":
                contents.append(t.Content(role="user", parts=[t.Part.from_text(text=m.content)]))
            elif m.role == "assistant":
                if m.raw is not None:  # preserves thought signatures required for multi-step tool calls
                    contents.append(m.raw)
                    continue
                parts = []
                if m.content:
                    parts.append(t.Part.from_text(text=m.content))
                for tc in m.tool_calls:
                    parts.append(t.Part(function_call=t.FunctionCall(name=tc.name, args=tc.args)))
                if parts:
                    contents.append(t.Content(role="model", parts=parts))
        flush_tool_responses()
        return contents

    def generate(self, system: str, messages: list[LLMMessage], tools: list[ToolSpec]) -> LLMResponse:
        t = self._types
        config = t.GenerateContentConfig(
            system_instruction=system,
            temperature=0.2,
            tools=[
                t.Tool(
                    function_declarations=[
                        t.FunctionDeclaration(name=s.name, description=s.description, parameters_json_schema=s.parameters)
                        for s in tools
                    ]
                )
            ],
            automatic_function_calling=t.AutomaticFunctionCallingConfig(disable=True),
        )
        try:
            resp = self._client.models.generate_content(model=self._model, contents=self._contents(messages), config=config)
        except Exception as exc:  # network, quota, safety, timeout …
            log.warning("gemini_error", extra={"error": type(exc).__name__})
            raise LLMError(f"{type(exc).__name__}: {exc}") from exc

        if not resp.candidates:
            raise LLMError("Gemini tidak mengembalikan kandidat respons.")
        content = resp.candidates[0].content
        parts = (content.parts if content else None) or []
        text = "".join(p.text for p in parts if getattr(p, "text", None) and not getattr(p, "thought", False))
        calls = []
        for i, p in enumerate(parts):
            fc = getattr(p, "function_call", None)
            if fc:
                calls.append(ToolCall(id=fc.id or f"call_{i}", name=fc.name, args=dict(fc.args or {})))
        usage = {}
        if resp.usage_metadata:
            usage = {
                "prompt_tokens": resp.usage_metadata.prompt_token_count,
                "output_tokens": resp.usage_metadata.candidates_token_count,
            }
        return LLMResponse(text=text.strip(), tool_calls=calls, raw=content, usage=usage)


class OpenAICompatibleProvider:
    """OpenAI / OpenRouter / Groq / local Ollama chat-completions tool-calling adapter via httpx."""

    name = "openai"

    def __init__(self, settings: Settings, base_url: str = "https://api.openai.com/v1"):
        if not settings.llm_api_key:
            raise LLMError("LLM_API_KEY wajib diisi untuk provider openai.")
        self._api_key = settings.llm_api_key
        self._model = settings.llm_model
        self._timeout = settings.llm_timeout_seconds
        self._base_url = base_url.rstrip("/")

    def generate(self, system: str, messages: list[LLMMessage], tools: list[ToolSpec]) -> LLMResponse:
        import json
        import httpx

        wire_msgs: list[dict[str, Any]] = [{"role": "system", "content": system}]
        for m in messages:
            if m.role == "user":
                wire_msgs.append({"role": "user", "content": m.content})
            elif m.role == "assistant":
                entry: dict[str, Any] = {"role": "assistant", "content": m.content or None}
                if m.tool_calls:
                    entry["tool_calls"] = [
                        {"id": tc.id, "type": "function", "function": {"name": tc.name, "arguments": json.dumps(tc.args)}}
                        for tc in m.tool_calls
                    ]
                wire_msgs.append(entry)
            elif m.role == "tool":
                wire_msgs.append(
                    {"role": "tool", "tool_call_id": m.tool_call_id or "call_0", "content": json.dumps(m.result or {})}
                )
        wire_tools = [
            {"type": "function", "function": {"name": s.name, "description": s.description, "parameters": s.parameters}}
            for s in tools
        ]
        try:
            resp = httpx.post(
                f"{self._base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
                json={"model": self._model, "messages": wire_msgs, "tools": wire_tools, "temperature": 0.2},
                timeout=self._timeout,
            )
            resp.raise_for_status()
            body = resp.json()
        except Exception as exc:
            raise LLMError(f"{type(exc).__name__}: {exc}") from exc

        choice = body["choices"][0]["message"]
        calls = []
        for i, tc in enumerate(choice.get("tool_calls") or []):
            fn = tc.get("function", {})
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {"_malformed_json": fn.get("arguments")}
            calls.append(ToolCall(id=tc.get("id") or f"call_{i}", name=fn.get("name", ""), args=args))
        return LLMResponse(text=(choice.get("content") or "").strip(), tool_calls=calls, usage=body.get("usage", {}))


_provider: Optional[LLMProvider] = None


def get_provider() -> LLMProvider:
    global _provider
    if _provider is None:
        s = get_settings()
        if s.llm_provider == "gemini":
            _provider = GeminiProvider(s)
        elif s.llm_provider == "openai":
            _provider = OpenAICompatibleProvider(s)
        else:
            from app.agent.mock_llm import MockProvider

            _provider = MockProvider()
    return _provider


def set_provider(provider: Optional[LLMProvider]) -> None:
    """Override provider (tests / dependency injection)."""
    global _provider
    _provider = provider
