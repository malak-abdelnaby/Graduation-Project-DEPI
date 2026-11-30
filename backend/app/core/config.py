"""Application settings, read from environment variables.

Every setting the backend uses lives here, so there is exactly one place to look.
pydantic-settings reads each field from an environment variable of the same name
(case-insensitive) and validates its type at start-up: a bad value fails fast with a
clear message instead of causing a confusing bug later.

All variables are documented in the repository's `.env.example`.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    app_env: Literal["development", "test", "production"] = "production"
    log_level: str = "INFO"

    # e.g. postgresql+psycopg://intervo:secret@db:5432/intervo
    database_url: str

    # Authentication (see docs/decisions/0004-auth-email-password-sessions.md)
    session_ttl_hours: int = Field(default=24 * 7, ge=1, le=24 * 90)
    # None means "secure unless APP_ENV=development" (browsers need HTTPS for Secure cookies)
    cookie_secure: bool | None = None
    password_min_length: int = Field(default=10, ge=8)

    # Rate limiting for login/registration, per window:
    # attempts per email address (strict) and per client IP (loose; see auth/router.py)
    auth_rate_limit_attempts: int = Field(default=10, ge=1)
    auth_ip_rate_limit_attempts: int = Field(default=100, ge=1)
    auth_rate_limit_window_seconds: int = Field(default=300, ge=1)

    # Storage for uploaded files (a Docker volume in Compose)
    upload_dir: str = "/data/uploads"

    # Machine learning (docs/ML_PIPELINE_GUIDE.md). The embedding model is baked into the
    # Docker image at this exact revision; training and runtime must use the same one.
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_revision: str = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
    embedding_cache_dir: str | None = None
    # Which exported model version to load; empty = the one named in artifacts/.../CURRENT.
    model_version: str = ""

    # Uploaded CV files are only needed while they are parsed. By default the file is
    # deleted right after extraction (privacy); the structured data stays.
    cv_keep_file: bool = False

    # Multilingual sentence embeddings (relevance in non-English answers, job matching).
    multilingual_embedding_model: str = (
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    )
    multilingual_embedding_revision: str = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"

    # ---- Generative AI (docs/LLM_INTEGRATION_GUIDE.md, ADR-0009) ----
    # "mock": templates and rules only. "ollama": a local open-weights model via Ollama.
    llm_provider: Literal["mock", "ollama"] = "mock"
    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_model: str = "qwen3.5:4b"
    llm_temperature: float = Field(default=0.3, ge=0, le=1.5)
    llm_context_tokens: int = Field(default=8192, ge=2048, le=131072)
    # Background work (evaluation, reports, roadmaps) may wait longer than a live turn.
    llm_timeout_seconds: float = Field(default=90.0, gt=0, le=600)
    # Live interview / assistant turns: fall back to rules rather than keep the user waiting.
    llm_interactive_timeout_seconds: float = Field(default=25.0, gt=0, le=120)
    llm_warmup: bool = True

    # ---- Speech (ADR-0010) ----
    stt_provider: Literal["none", "faster_whisper"] = "faster_whisper"
    stt_model: str = "small"
    stt_model_dir: str | None = None
    stt_device: str = "cpu"
    stt_compute_type: str = "int8"
    stt_max_seconds: int = Field(default=300, ge=10, le=1800)
    # Recorded audio is never stored: decoded in memory, transcribed, discarded.
    tts_provider: Literal["browser", "piper"] = "browser"
    piper_binary: str = "piper"
    piper_voices_dir: str = "/opt/piper/voices"
    # language -> voice file name (without .onnx), for example
    # "en:en_US-lessac-medium,ar:ar_JO-kareem-medium"
    piper_voices: str = ""

    # ---- Job recommendations (ADR-0013) ----
    job_providers: str = "arbeitnow,himalayas,jobicy,remoteok,greenhouse,lever,ashby,adzuna,jooble"
    greenhouse_boards: str = "gitlab,airbnb,stripe,databricks,cloudflare,figma,dropbox,reddit"
    lever_companies: str = "palantir,spotify,plaid,netflix"
    ashby_boards: str = "ramp,notion,openai,linear,vercel,supabase"
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_country: str = "gb"
    jooble_api_key: str = ""
    job_http_timeout_seconds: float = Field(default=15.0, gt=0, le=60)
    job_cache_minutes: int = Field(default=360, ge=5, le=60 * 24 * 7)
    job_listing_ttl_days: int = Field(default=30, ge=1, le=120)
    job_fetch_enabled: bool = True

    @field_validator("cookie_secure", mode="before")
    @classmethod
    def _empty_means_auto(cls, value: object) -> object:
        # `COOKIE_SECURE=` (empty) in .env means "decide automatically".
        return None if value == "" else value

    @staticmethod
    def csv(value: str) -> list[str]:
        return [item.strip() for item in value.split(",") if item.strip()]

    @property
    def piper_voice_map(self) -> dict[str, str]:
        pairs = (item.split(":", 1) for item in self.csv(self.piper_voices) if ":" in item)
        return {lang.strip(): voice.strip() for lang, voice in pairs}

    @property
    def session_cookie_secure(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.app_env != "development"


SESSION_COOKIE_NAME = "intervo_session"
CSRF_HEADER_NAME = "X-Requested-With"
CSRF_HEADER_VALUE = "intervo"


@lru_cache
def get_settings() -> Settings:
    """Return the settings, created once and then reused (and replaceable in tests)."""
    return Settings()  # type: ignore[call-arg]  # values come from the environment
