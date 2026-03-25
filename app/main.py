"""Application entry point.

The orchestrator is built once inside the lifespan context manager and stored
on app.state so that FastAPI workers remain stateless — no module-level
singletons are created at import time.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI

from app.api.v1.routes.chat import router as chat_router
from app.core.container import build_orchestrator
from app.core.logging import configure_logging


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
    """Build the object graph once at startup; tear down on shutdown."""
    application.state.orchestrator = build_orchestrator()
    yield
    # Future: close DB / Redis connections here


def create_app() -> FastAPI:
    configure_logging()
    application = FastAPI(
        title="HR Assistant Backend",
        description="Gemini tool-use powered HR chatbot with Zoho People integration.",
        version="1.0.0",
        lifespan=lifespan,
    )
    application.include_router(chat_router, prefix="/api/v1")

    @application.get("/health", tags=["ops"])
    async def health() -> dict:
        return {"status": "ok"}

    return application


app = create_app()
