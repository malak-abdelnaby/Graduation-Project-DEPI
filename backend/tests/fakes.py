"""Test doubles for the AI and speech engines (tests never call real models)."""

from collections.abc import Callable
from typing import Any

from app.speech.stt import Segment, Transcript


class FakeAIProvider:
    """A 'generative' provider whose replies are scripted per output schema.

    responses maps an output schema's class name (e.g. "InterviewerTurnOut") to either a
    dict or a function (system, user) -> dict. Every call is recorded for assertions.
    """

    generative = True
    name = "fake-ai"
    model = "fake"

    def __init__(self, responses: dict[str, Any] | None = None) -> None:
        self.responses: dict[str, Any] = responses or {}
        self.calls: list[tuple[str, str, str]] = []

    def complete_json(self, system: str, user: str, schema: type, **_: Any) -> dict[str, Any]:
        self.calls.append((schema.__name__, system, user))
        reply = self.responses.get(schema.__name__)
        if reply is None:
            raise RuntimeError(f"no scripted reply for {schema.__name__}")
        return reply(system, user) if callable(reply) else reply

    def write_answer_feedback(self, data: Any) -> dict[str, Any]:
        return {
            "assessment": "Clear answer.",
            "strengths": ["Specific."],
            "improvements": ["Add a metric."],
        }

    def write_session_summary(self, data: Any) -> dict[str, Any]:
        return {
            "summary": "Good session.",
            "learning_priorities": ["Practise caching."],
            "next_practice": ["One more interview."],
        }

    def status(self) -> dict[str, Any]:
        return {"provider": "fake", "reachable": True}


class FakeSTT:
    name = "fake-stt"

    def __init__(
        self,
        text: str = "I used Python and SQL. Um, I built an API.",
        language: str = "en",
        duration: float = 12.0,
    ) -> None:
        self.text = text
        self.language = language
        self.duration = duration
        self.calls: list[str | None] = []

    def available(self) -> bool:
        return True

    def transcribe(self, audio: bytes, language: str | None) -> Transcript:
        self.calls.append(language)
        half = self.duration / 2
        return Transcript(
            text=self.text,
            language=self.language,
            language_probability=0.98,
            duration=self.duration,
            segments=[
                Segment(0.0, half - 1.5, self.text[: len(self.text) // 2]),
                Segment(half + 1.0, self.duration, self.text[len(self.text) // 2 :]),
            ],
            model=self.name,
        )


# A minimal valid WebM header (EBML magic) followed by filler; FakeSTT never decodes it.
FAKE_WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 64


def scripted(fn: Callable[[str, str], dict[str, Any]]) -> Callable[[str, str], dict[str, Any]]:
    return fn
