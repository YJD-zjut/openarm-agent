# Extracted from PyRUA-Lean openai_runtime.py (Apache-2.0). See README.md.
from __future__ import annotations
from typing import Any
_QWEN_ONLY_BODY_KEYS = frozenset({"top_k", "separate_reasoning", "chat_template_kwargs"})
def build_openai_tools_body(
    *,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    temperature: float | None,
    max_tokens: int | None,
    extra_body: dict[str, Any] | None,
    reasoning_effort: str | None,
    prompt_cache_key: str | None = None,
) -> dict[str, Any]:
    """Build a clean OpenAI Chat Completions request body for ``api_protocol="openai_tools"``."""
    body: dict[str, Any] = {"model": model, "messages": messages, "tools": tools}
    if extra_body:
        for key, value in extra_body.items():
            if key in _QWEN_ONLY_BODY_KEYS:
                continue
            if reasoning_effort and key in ("temperature", "top_p"):
                continue
            body[key] = value
    if reasoning_effort:
        body["reasoning_effort"] = reasoning_effort
    elif temperature is not None:
        body["temperature"] = temperature
    if max_tokens:
        body["max_completion_tokens"] = max_tokens
    if prompt_cache_key and "prompt_cache_key" not in body:
        body["prompt_cache_key"] = prompt_cache_key
    return body
