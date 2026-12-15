"""Ollama client (local, open-source models; no per-token bill).

Config (backend/.env):
  WEXLO_AI_MODEL   model tag, default qwen2.5:7b (pick with scripts/ai_benchmark.py)
  OLLAMA_URL       default http://127.0.0.1:11434
  WEXLO_AI         set to "off" to always use the rule-based answers
"""

from __future__ import annotations

import os
from typing import Any

import httpx

DEFAULT_MODEL = "qwen2.5:7b"


class LLMError(RuntimeError):
    pass


class OllamaClient:
    def __init__(self, model: str | None = None, url: str | None = None, timeout: float = 90.0):
        self.model = model or os.getenv("WEXLO_AI_MODEL", DEFAULT_MODEL)
        self.url = (url or os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")).rstrip("/")
        self.timeout = timeout

    def available(self) -> bool:
        try:
            r = httpx.get(f"{self.url}/api/tags", timeout=1.5)
            r.raise_for_status()
        except Exception:
            return False
        names = {m.get("name", "") for m in r.json().get("models", [])}
        want = self.model if ":" in self.model else f"{self.model}:latest"
        return want in names or self.model in names

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0},
        }
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]
        try:
            r = httpx.post(f"{self.url}/api/chat", json=body, timeout=self.timeout)
            r.raise_for_status()
            return r.json().get("message", {})
        except Exception as e:  # network, timeout, bad JSON
            raise LLMError(str(e)) from e


def get_llm() -> OllamaClient | None:
    if os.getenv("WEXLO_AI", "").lower() == "off":
        return None
    return OllamaClient()
