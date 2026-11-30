"""Languages Intervo supports, and how each one is described to models and speech engines.

Adding a language: add an entry here, a UI dictionary in the frontend, and (optionally)
speech voices. Nothing else needs to change (ADR-0011).
"""

from dataclasses import dataclass
from typing import Literal

LanguageCode = Literal["en", "ar", "ar-EG"]


@dataclass(frozen=True)
class Language:
    code: str
    name: str  # English name, used inside prompts
    native_name: str
    ui_locale: str  # which UI dictionary to use
    stt_code: str  # Whisper language code
    rtl: bool
    instruction: str  # how the model should write


LANGUAGES: dict[str, Language] = {
    "en": Language(
        code="en",
        name="English",
        native_name="English",
        ui_locale="en",
        stt_code="en",
        rtl=False,
        instruction="Write in clear, professional English.",
    ),
    "ar": Language(
        code="ar",
        name="Arabic",
        native_name="العربية",
        ui_locale="ar",
        stt_code="ar",
        rtl=True,
        instruction=(
            "Write in Modern Standard Arabic. Keep technical terms, product names and code "
            "in English (Latin script) where professionals normally do, e.g. API, SQL, Docker."
        ),
    ),
    "ar-EG": Language(
        code="ar-EG",
        name="Egyptian Arabic",
        native_name="العربية المصرية",
        ui_locale="ar",
        stt_code="ar",
        rtl=True,
        instruction=(
            "Write in natural, polite Egyptian Arabic (العامية المصرية) as a professional "
            "interviewer in Cairo would speak. Keep technical terms in English (Latin script), "
            "e.g. API, database, Docker."
        ),
    ),
}

DEFAULT_LANGUAGE = "en"


def get_language(code: str | None) -> Language:
    return LANGUAGES.get(code or DEFAULT_LANGUAGE, LANGUAGES[DEFAULT_LANGUAGE])


def is_english(code: str | None) -> bool:
    return get_language(code).code == "en"


_ARABIC = range(0x0600, 0x06FF + 1)


def detect_script_language(text: str) -> str | None:
    """Very small detector: 'ar' if most letters are Arabic script, 'en' if Latin, else None.

    Used only to *record* what language an answer was in (never to override the user's
    chosen language). Mixed Arabic/English answers are common; the majority script wins.
    """
    arabic = sum(1 for ch in text if ord(ch) in _ARABIC and ch.isalpha())
    latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    if arabic + latin < 3:
        return None
    return "ar" if arabic >= latin else "en"
