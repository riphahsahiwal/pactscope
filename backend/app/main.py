"""PactScope FastAPI application entrypoint.

Run locally with::

    uvicorn app.main:app --reload --port 8001

from ``backend/`` (see the Makefile at the repository root).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import router as v1_router
from app.core.config import get_settings
from app.core.errors import (
    ApiError,
    api_error_handler,
    starlette_http_exception_handler,
    unhandled_error_handler,
)
from app.core.request_id import RequestIdMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup: reset versions stuck in ``processing`` (M1, doc 02 §8).

    If the API process died mid-extraction, the version row stays
    ``processing`` forever. On boot, any such row older than the
    threshold is moved to ``failed`` (STALE_JOB) so the user can
    retry from the UI. A failure here must not prevent startup —
    the reset is best-effort at boot and is covered by its own test.
    """
    try:
        from app.database.session import get_session_factory
        from app.services.ingestion import reset_stale_processing

        settings = get_settings()
        factory = get_session_factory()
        with factory() as db:
            reset = reset_stale_processing(db, stale_minutes=settings.stale_processing_minutes)
            if reset:
                print(f"startup: reset {reset} stale processing version(s) to failed")
    except Exception as exc:  # noqa: BLE001 — startup must not fail on the reset
        print(f"startup: stale-job reset skipped ({exc})")
    yield


def create_app() -> FastAPI:
    """Build the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="PactScope API",
        version=settings.app_version,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )
    from starlette.exceptions import HTTPException as StarletteHTTPException

    app.add_exception_handler(ApiError, api_error_handler)
    app.add_exception_handler(StarletteHTTPException, starlette_http_exception_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)
    app.include_router(v1_router, prefix="/api/v1")
    return app


app = create_app()
