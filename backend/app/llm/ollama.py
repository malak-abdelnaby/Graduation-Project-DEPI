"""OllamaProvider: a local open-weights model served by Ollama (ADR-0009).

Nothing leaves the machine: the backend talks to Ollama over HTTP (host install or the
`ollama` Compose profile). Every request asks for JSON that matches a Pydantic schema
(Ollama's structured outputs), and the reply is validated again by `call_provider`.
"""

import json
import logging
import threading
from typing import Any

import httpx
from pydantic import BaseModel

from app.core.config import get_settings
from app.llm.prompts import answer_feedback_messages, session_summary_messages
from app.llm.schemas import AnswerFeedback, AnswerFeedbackInput, SessionSummary, SessionSummaryInput

logger = logging.getLogger(__name__)


class OllamaError(Exception):
    pass


class OllamaProvider:
    generative = True

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.model = model or settings.ollama_model
        self.name = f"ollama:{self.model}"[:40]
        self._settings = settings
        self._client = httpx.Client(
            base_url=self.base_url,
            transport=transport,
            timeout=httpx.Timeout(settings.llm_timeout_seconds, connect=5.0),
        )
        self._think_supported = True
        self._lock = threading.Lock()

    # ---- generic structured completion ----

    def complete_json(
        self,
        system: str,
        user: str,
        schema: type[BaseModel],
        *,
        timeout: float | None = None,
        temperature: float | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "stream": False,
            "format": schema.model_json_schema(),
            "keep_alive": "30m",
            "options": {
                "temperature": self._settings.llm_temperature
                if temperature is None
                else temperature,
                "num_ctx": self._settings.llm_context_tokens,
            },
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if self._think_supported:
            payload["think"] = False  # reasoning traces add latency and are never shown
        response = self._post("/api/chat", payload, timeout)
        if response.status_code == 400 and "think" in response.text.lower():
            # Some models reject the `think` flag; remember and retry without it.
            self._think_supported = False
            payload.pop("think", None)
            response = self._post("/api/chat", payload, timeout)
        if response.status_code != 200:
            raise OllamaError(f"HTTP {response.status_code}")
        content = (response.json().get("message") or {}).get("content", "")
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise OllamaError("model returned invalid JSON") from exc
        if not isinstance(data, dict):
            raise OllamaError("model returned a non-object")
        return data

    def _post(self, path: str, payload: dict[str, Any], timeout: float | None) -> httpx.Response:
        try:
            return self._client.post(
                path,
                json=payload,
                timeout=httpx.Timeout(timeout or self._settings.llm_timeout_seconds, connect=5.0),
            )
        except httpx.HTTPError as exc:
            raise OllamaError(type(exc).__name__) from exc

    # ---- health and warm-up ----

    def status(self) -> dict[str, Any]:
        try:
            response = self._client.get("/api/tags", timeout=3.0)
            names = {m.get("name") for m in response.json().get("models", [])}
        except (httpx.HTTPError, ValueError):
            return {"provider": "ollama", "model": self.model, "reachable": False}
        return {
            "provider": "ollama",
            "model": self.model,
            "reachable": True,
            "model_installed": self.model in names or f"{self.model}:latest" in names,
        }

    def warm_up(self) -> None:
        """Load the model into memory so the first real request is fast."""
        with self._lock:
            try:
                self._client.post(
                    "/api/generate",
                    json={"model": self.model, "prompt": "", "keep_alive": "30m"},
                    timeout=httpx.Timeout(600.0, connect=5.0),
                )
                logger.info("llm warm-up finished", extra={"fields": {"model": self.model}})
            except httpx.HTTPError as exc:
                logger.warning(
                    "llm warm-up failed", extra={"fields": {"error": type(exc).__name__}}
                )

    # ---- the two original LLMProvider tasks ----

    def write_answer_feedback(self, data: AnswerFeedbackInput) -> dict[str, Any]:
        system, user = answer_feedback_messages(data)
        return self.complete_json(system, user, AnswerFeedback)

    def write_session_summary(self, data: SessionSummaryInput) -> dict[str, Any]:
        system, user = session_summary_messages(data)
        return self.complete_json(system, user, SessionSummary)
