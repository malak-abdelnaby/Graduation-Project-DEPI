"""Audio observations: things measured from a spoken answer by fixed rules (ADR-0012).

Measured, and labelled as such: speaking pace, filler words, long pauses, repeated
phrases. Deliberately NOT inferred: personality, emotion, confidence, intelligence or any
other trait. Voice can't support those claims.

Known limits (shown in reports): Whisper tends to drop hesitation sounds, so filler counts
are a lower bound; pace bands are conventions, not norms; pauses are gaps between speech
segments after voice-activity detection.
"""

import re
from collections import Counter
from typing import Any

from app.speech.stt import Segment

METRICS_VERSION = "audio-1"

FILLERS: dict[str, list[str]] = {
    "en": [
        "um",
        "umm",
        "uh",
        "uhh",
        "erm",
        "er",
        "ah",
        "hmm",
        "you know",
        "i mean",
        "sort of",
        "kind of",
        "basically",
    ],
    "ar": ["يعني", "اه", "آه", "امم", "اممم", "ممم", "ايه", "إيه", "بص", "طيب يعني", "يعني ايه"],
}
# Typical conversational pace, words per minute (conventions used for the label only).
PACE_BANDS: dict[str, tuple[int, int]] = {"en": (110, 170), "ar": (80, 140)}
LONG_PAUSE_SECONDS = 2.0
_STOP = {
    "the",
    "a",
    "and",
    "to",
    "of",
    "in",
    "i",
    "it",
    "is",
    "that",
    "و",
    "في",
    "من",
    "على",
    "ان",
    "اللي",
}


def _words(text: str) -> list[str]:
    return re.findall(r"[\w']+", text.lower())


def count_fillers(text: str, language: str) -> dict[str, int]:
    lowered = f" {' '.join(_words(text))} "
    counts: dict[str, int] = {}
    for filler in sorted(FILLERS.get(language, FILLERS["en"]), key=len, reverse=True):
        n = lowered.count(f" {filler} ")
        if n:
            counts[filler] = n
            lowered = lowered.replace(f" {filler} ", " ")
    return counts


def repeated_phrases(text: str, n: int = 3, min_repeats: int = 3) -> list[str]:
    words = _words(text)
    grams = Counter(
        " ".join(words[i : i + n])
        for i in range(len(words) - n + 1)
        if not all(w in _STOP for w in words[i : i + n])
    )
    return [g for g, c in grams.most_common(5) if c >= min_repeats]


def compute_audio_metrics(
    text: str, segments: list[Segment], duration: float, language: str | None
) -> dict[str, Any]:
    lang = "ar" if (language or "").startswith("ar") else "en"
    words = _words(text)
    speech_seconds = sum(max(s.end - s.start, 0.0) for s in segments) or duration
    wpm = round(len(words) / (speech_seconds / 60), 1) if speech_seconds > 0 and words else 0.0
    low, high = PACE_BANDS[lang]
    pace = "slow" if wpm < low else "fast" if wpm > high else "typical"
    gaps = [
        round(b.start - a.end, 2)
        for a, b in zip(segments, segments[1:], strict=False)
        if b.start - a.end >= LONG_PAUSE_SECONDS
    ]
    fillers = count_fillers(text, lang)
    filler_total = sum(fillers.values())
    return {
        "version": METRICS_VERSION,
        "duration_seconds": round(duration, 1),
        "speech_seconds": round(speech_seconds, 1),
        "word_count": len(words),
        "words_per_minute": wpm,
        "pace": pace,
        "pace_band": [low, high],
        "filler_count": filler_total,
        "fillers_per_100_words": round(100 * filler_total / len(words), 1) if words else 0.0,
        "top_fillers": sorted(fillers, key=lambda f: -fillers[f])[:3],
        "long_pauses": len(gaps),
        "longest_pause_seconds": max(gaps) if gaps else 0.0,
        "repeated_phrases": repeated_phrases(text),
    }
