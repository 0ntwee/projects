"""Minimal Ollama HTTP client.

Uses only the standard library so the agent runs in a thin venv.
We deliberately do NOT use Ollama's native "tools" field — the 1.5B
model does not have the `tools` capability and follows our JSON
schema more reliably when we hand-roll the contract in the prompt.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any


DEFAULT_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")


@dataclass
class ChatResponse:
    content: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_duration_ns: int = 0
    elapsed: float = 0.0
    raw: dict[str, Any] = field(default_factory=dict)


class OllamaError(RuntimeError):
    pass


class OllamaClient:
    def __init__(
        self,
        host: str = DEFAULT_HOST,
        model: str = "qwen2.5:1.5b-instruct-q4_K_M",
        timeout: int = 180,
    ) -> None:
        self.host = host.rstrip("/")
        self.model = model
        self.timeout = timeout
        # Conversation-level token stats (for the /stats command).
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.total_requests = 0
        self.total_elapsed = 0.0

    # --- transport ----------------------------------------------------

    def _get(self, path: str) -> dict:
        req = urllib.request.Request(f"{self.host}{path}", method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.URLError as e:
            raise OllamaError(f"Cannot reach Ollama at {self.host}: {e}") from e

    def _post(self, path: str, payload: dict) -> dict:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.host}{path}",
            data=data,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.URLError as e:
            raise OllamaError(f"Cannot reach Ollama at {self.host}: {e}") from e

    def list_models(self) -> list[dict]:
        out = self._get("/api/tags")
        return out.get("models", [])

    def is_alive(self) -> bool:
        try:
            self.list_models()
            return True
        except OllamaError:
            return False

    # --- high level ---------------------------------------------------

    def chat(
        self,
        messages: list[dict],
        max_tokens: int = 400,
        temperature: float = 0.0,
        stop: list[str] | None = None,
    ) -> ChatResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        if stop:
            payload["options"]["stop"] = stop

        t0 = time.time()
        raw = self._post("/api/chat", payload)
        elapsed = time.time() - t0

        msg = raw.get("message", {}) or {}
        content = msg.get("content", "") or ""

        resp = ChatResponse(
            content=content,
            model=raw.get("model", self.model),
            prompt_tokens=raw.get("prompt_eval_count", 0) or 0,
            completion_tokens=raw.get("eval_count", 0) or 0,
            total_duration_ns=raw.get("total_duration", 0) or 0,
            elapsed=elapsed,
            raw=raw,
        )
        self.total_prompt_tokens += resp.prompt_tokens
        self.total_completion_tokens += resp.completion_tokens
        self.total_requests += 1
        self.total_elapsed += elapsed
        return resp

    def stats(self) -> dict:
        return {
            "model": self.model,
            "requests": self.total_requests,
            "prompt_tokens": self.total_prompt_tokens,
            "completion_tokens": self.total_completion_tokens,
            "total_tokens": self.total_prompt_tokens + self.total_completion_tokens,
            "elapsed_sec": round(self.total_elapsed, 2),
            "tokens_per_sec": round(
                self.total_completion_tokens / self.total_elapsed, 2
            )
            if self.total_elapsed > 0
            else 0.0,
        }
