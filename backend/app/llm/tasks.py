"""Generic AI tasks with rule-based fallbacks.

A task bundles: the instructions (system prompt), a builder that turns a typed input into
the user message (fencing untrusted parts), the output schema, and a deterministic
fallback. `run_task` uses the model when one is configured and falls back to the rules
otherwise or on failure, always telling the caller which one produced the result.

    result = run_task(INTERVIEWER_TURN, data, interactive=True)
    result.value      # validated output (or None if neither path produced one)
    result.source     # "ai" | "rules" | None
    result.provider   # e.g. "ollama:qwen3.5:4b" or "rules"
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel

from app.core.config import get_settings
from app.llm.provider import ProviderError, call_provider, get_llm_provider
from app.llm.safety import UNTRUSTED_PREAMBLE

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Task[I, O: BaseModel]:
    name: str
    instructions: str
    output: type[O]
    build: Callable[[I], str]
    fallback: Callable[[I], O | None] | None = None
    temperature: float | None = None
    # Optional semantic check on a validated output (e.g. evidence must quote the input).
    # Returns the cleaned output, or None to reject it.
    verify: Callable[[I, O], O | None] | None = None


@dataclass(frozen=True)
class TaskResult[O: BaseModel]:
    value: O | None
    source: str | None  # "ai" or "rules"
    provider: str
    error: str | None = None


def ai_available() -> bool:
    return bool(getattr(get_llm_provider(), "generative", False))


def run_task[I, O: BaseModel](
    task: Task[I, O],
    data: I,
    *,
    interactive: bool = False,
    language_instruction: str = "",
    timeout: float | None = None,
) -> TaskResult[O]:
    provider = get_llm_provider()
    error: str | None = None
    if getattr(provider, "generative", False):
        settings = get_settings()
        timeout = timeout or (
            settings.llm_interactive_timeout_seconds
            if interactive
            else settings.llm_timeout_seconds
        )
        system = "\n\n".join(
            part for part in (task.instructions, language_instruction, UNTRUSTED_PREAMBLE) if part
        )
        user = task.build(data)
        try:
            value = call_provider(
                lambda: provider.complete_json(
                    system, user, task.output, timeout=timeout, temperature=task.temperature
                ),
                task.output,
                attempts=1 if interactive else 2,
                timeout=timeout + 2,
            )
            if task.verify is not None:
                checked = task.verify(data, value)
                if checked is None:
                    raise ProviderError("output failed verification")
                value = checked
            return TaskResult(value=value, source="ai", provider=provider.name)
        except ProviderError as exc:
            error = str(exc)
            logger.warning("ai task failed", extra={"fields": {"task": task.name, "error": error}})
    if task.fallback is not None:
        fallback = task.fallback(data)
        if fallback is not None:
            return TaskResult(value=fallback, source="rules", provider="rules", error=error)
    return TaskResult(value=None, source=None, provider=provider.name, error=error)
