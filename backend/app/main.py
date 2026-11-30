"""The FastAPI application: this is where all the pieces are wired together.

Start it with:  uvicorn app.main:app
Interactive API docs (OpenAPI): /api/docs
"""

import asyncio
import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.assistant.router import router as assistant_router
from app.auth.router import router as auth_router
from app.careers.router import capabilities_router
from app.careers.router import router as career_router
from app.core.body_limit import BodySizeLimitMiddleware
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import CsrfHeaderMiddleware, RequestContextMiddleware
from app.cv.router import router as cv_router
from app.cv.router import skills_router
from app.dashboard.router import router as dashboard_router
from app.health.router import router as health_router
from app.interviews.router import router as interviews_router
from app.jobs.router import roles_router
from app.jobs.router import router as jobs_router
from app.llm.provider import get_llm_provider
from app.ml.embeddings import embed_multilingual
from app.ml.inference import get_correctness_service
from app.profiles.router import router as profile_router
from app.questions.bank import get_bank
from app.recommendations.router import applications_router
from app.recommendations.router import router as recommendations_router
from app.reports.router import progress_router
from app.reports.router import router as reports_router
from app.roadmaps.router import router as roadmap_router
from app.speech.router import router as speech_router
from app.speech.stt import FasterWhisperSTT, get_stt

# 5 MB CV plus room for the multipart envelope. Only audio uploads are larger.
MAX_REQUEST_BYTES = 6 * 1024 * 1024
AUDIO_REQUEST_BYTES = 13 * 1024 * 1024


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Load and validate the skills taxonomy, roles and question bank once at start-up.
    # A broken bank file stops the app here with a clear error, not on a user's request.
    bank = get_bank()
    logging.getLogger(__name__).info(
        "question bank loaded",
        extra={"fields": {"version": bank.version, "questions": len(bank.questions)}},
    )
    # Load the trained model (and the embedding model it needs) once, before serving.
    # If that fails, the service falls back to a labelled heuristic instead of crashing.
    await asyncio.to_thread(get_correctness_service().load)
    settings = get_settings()
    # Warm the local LLM and the speech model in the background so the first interview turn
    # doesn't pay the model-loading cost. Failures only log; features fall back to rules.
    provider = get_llm_provider()
    if (
        settings.llm_warmup
        and getattr(provider, "generative", False)
        and settings.app_env != "test"
    ):
        threading.Thread(target=provider.warm_up, daemon=True, name="llm-warmup").start()  # type: ignore[attr-defined]
    stt = get_stt()
    if isinstance(stt, FasterWhisperSTT) and settings.app_env != "test" and stt.available():
        threading.Thread(target=stt.warm_up, daemon=True, name="stt-warmup").start()
    # The multilingual encoder (job matching, Arabic answers) is loaded lazily; warming it
    # here keeps the first recommendations request from taking ~15 s.
    if settings.app_env != "test":
        threading.Thread(target=_warm_multilingual, daemon=True, name="embed-warmup").start()
    yield


def _warm_multilingual() -> None:
    try:
        embed_multilingual(["warm-up"], cache=False)
    except Exception:  # noqa: BLE001 - only a latency optimisation; real calls report errors
        logging.getLogger(__name__).warning("multilingual encoder warm-up failed")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="Intervo API",
        version="2.0.0",
        description="Backend for Intervo, an interview-practice platform.",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    # Middleware added last runs first: RequestContext wraps everything.
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_bytes=MAX_REQUEST_BYTES,
        path_limits={"/transcribe": AUDIO_REQUEST_BYTES},
    )
    app.add_middleware(CsrfHeaderMiddleware)
    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)

    for router in (
        health_router,
        auth_router,
        profile_router,
        cv_router,
        skills_router,
        roles_router,
        jobs_router,
        interviews_router,
        reports_router,
        progress_router,
        career_router,
        capabilities_router,
        speech_router,
        recommendations_router,
        applications_router,
        roadmap_router,
        assistant_router,
        dashboard_router,
    ):
        app.include_router(router)
    return app


app = create_app()
