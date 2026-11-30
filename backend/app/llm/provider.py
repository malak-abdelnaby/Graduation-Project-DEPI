"""The LLM provider interface, and the safety wrapper every call goes through.

The rest of Intervo never talks to a language model directly. It asks for a *task*
(answer feedback, an interviewer turn, CV extraction, …), passing structured inputs, and
gets back a validated Pydantic object. Two providers exist (ADR-0002, ADR-0009):

- `MockLLMProvider` (`LLM_PROVIDER=mock`): deterministic templates, no model.
- `OllamaProvider` (`LLM_PROVIDER=ollama`): a local open-weights model.

Generic tasks live in app/llm/tasks.py; each has a rule-based fallback, so features keep
working (and say so) when no model is available.
"""

import concurrent.futures
import logging
from collections.abc import Callable
from functools import lru_cache
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.llm.schemas import AnswerFeedback, AnswerFeedbackInput, SessionSummary, SessionSummaryInput

logger = logging.getLogger(__name__)


class LLMProvider(Protocol):
    name: str  # stored with every result, e.g. "mock-v1" or "ollama:qwen3.5:4b"
    generative: bool  # False for the mock: generic tasks then use their rule fallbacks

    def write_answer_feedback(self, data: AnswerFeedbackInput) -> AnswerFeedback | dict: ...

    def write_session_summary(self, data: SessionSummaryInput) -> SessionSummary | dict: ...

    def complete_json(
        self,
        system: str,
        user: str,
        schema: type[BaseModel],
        *,
        timeout: float | None = None,
        temperature: float | None = None,
    ) -> dict[str, Any]: ...

    def status(self) -> dict[str, Any]: ...


class ProviderError(Exception):
    """The provider failed, timed out, or kept returning invalid output."""


_executor = concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="llm")


def call_provider[T: BaseModel](
    task: Callable[[], BaseModel | dict],
    output: type[T],
    attempts: int = 2,
    timeout: float | None = None,
) -> T:
    """Run one provider call with a time limit, validate the result, retry once on failure.

    - timeout: a slow provider can't hold a request forever;
    - validation: the result must match the output schema exactly, or it's rejected;
    - bounded retries: at most `attempts` tries, then ProviderError.
    """
    limit = timeout or get_settings().llm_timeout_seconds
    last_error = "unknown error"
    for attempt in range(1, attempts + 1):
        future = _executor.submit(task)
        try:
            raw = future.result(timeout=limit)
            return output.model_validate(raw.model_dump() if isinstance(raw, BaseModel) else raw)
        except concurrent.futures.TimeoutError:
            future.cancel()
            last_error = f"timed out after {limit}s"
            break  # a timeout won't get better by asking again while the user waits
        except ValidationError as exc:
            last_error = f"invalid output: {exc.error_count()} validation error(s)"
        except Exception as exc:  # noqa: BLE001 - any provider failure is handled the same way
            last_error = type(exc).__name__
        logger.warning(
            "LLM provider call failed", extra={"fields": {"attempt": attempt, "error": last_error}}
        )
    raise ProviderError(last_error)


_override: LLMProvider | None = None


def set_llm_provider(provider: LLMProvider | None) -> None:
    """Replace the configured provider (tests use a fake generative provider)."""
    global _override
    _override = provider


def get_llm_provider() -> LLMProvider:
    return _override if _override is not None else _configured_provider()


@lru_cache
def _configured_provider() -> LLMProvider:
    name = get_settings().llm_provider
    if name == "ollama":
        from app.llm.ollama import OllamaProvider

        return OllamaProvider()
    from app.llm.mock import MockLLMProvider

    return MockLLMProvider()
