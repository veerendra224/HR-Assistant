"""Chat API route."""
from __future__ import annotations

import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from google.genai.errors import ClientError
from pydantic import BaseModel

from app.orchestration.chat_orchestrator import ChatOrchestrator

logger = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])


# ── Dependency provider ─────────────────────────────────────────────────────

def get_orchestrator(request: Request) -> ChatOrchestrator:
    """FastAPI dependency — reads orchestrator from app.state.

    Override in tests via app.dependency_overrides[get_orchestrator].
    """
    return request.app.state.orchestrator


# ── Request / response models ───────────────────────────────────────────────

class ChatRequest(BaseModel):
    user_id: str
    conversation_id: str
    message: str


class ChatResponse(BaseModel):
    response: str


# ── Helpers ─────────────────────────────────────────────────────────────────

def _retry_hint(message: str) -> str:
    # Match patterns like "retry in 4.769208089s" or "retry in 60 seconds"
    m = re.search(r"retry[_ ]in\s+([\d.]+\s*s(?:ec(?:ond)?s?)?)", message, re.IGNORECASE)
    return f" Retry in {m.group(1).strip()}." if m else ""


# ── Endpoint ────────────────────────────────────────────────────────────────

@router.post("/chat", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    orchestrator: ChatOrchestrator = Depends(get_orchestrator),
) -> ChatResponse:
    try:
        text = await orchestrator.handle(req.user_id, req.conversation_id, req.message)
        return ChatResponse(response=text)

    except ClientError as exc:
        detail_str = str(exc)
        status = getattr(exc, "status_code", 0)

        # 429 — free-tier quota exhausted
        if status == 429 or "RESOURCE_EXHAUSTED" in detail_str:
            hint = _retry_hint(detail_str)
            logger.warning("Gemini quota exceeded for user=%s: %s", req.user_id, detail_str)
            raise HTTPException(
                status_code=429,
                detail=(
                    f"Gemini free-tier quota exceeded.{hint} "
                    "Try again later or check https://ai.google.dev/gemini-api/docs/rate-limits"
                ),
            ) from exc

        # 400 — invalid API key
        if "API_KEY_INVALID" in detail_str or (status == 400 and "API key" in detail_str):
            logger.error("Gemini API key invalid. Check GEMINI_API_KEY in .env")
            raise HTTPException(
                status_code=502,
                detail=(
                    "Gemini API key is invalid or missing. "
                    "Set GEMINI_API_KEY in your .env — "
                    "get a free key at https://aistudio.google.com/app/apikey"
                ),
            ) from exc

        # 404 — model not found (wrong model name or not available on this API version)
        if status == 404 or "NOT_FOUND" in detail_str:
            logger.error("Gemini model not found: %s", detail_str)
            raise HTTPException(
                status_code=502,
                detail=(
                    "Gemini model not found. "
                    "Set GEMINI_MODEL=gemini-2.0-flash-lite in your .env — "
                    "this is the recommended free-tier model for the current SDK. "
                    "gemini-1.5-flash is NOT available on the v1beta endpoint used by google-genai>=1.5."
                ),
            ) from exc

        # Other Gemini errors
        logger.exception(
            "Gemini ClientError in /chat for user=%s conversation=%s",
            req.user_id,
            req.conversation_id,
        )
        raise HTTPException(status_code=502, detail=f"Gemini API error: {exc}") from exc

    except Exception as exc:  # noqa: BLE001
        logger.exception(
            "Unhandled error in /chat for user=%s conversation=%s",
            req.user_id,
            req.conversation_id,
        )
        raise HTTPException(status_code=500, detail="Internal server error") from exc
