"""Central configuration loaded from environment / .env file."""
from __future__ import annotations

import logging
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Google Gemini (FREE — get key at https://aistudio.google.com/app/apikey)
    # gemini-2.0-flash-lite: 1500 req/day free, works with google-genai SDK >= 1.5 (v1beta)
    # gemini-1.5-flash: NOT available on v1beta endpoint used by this SDK version
    # gemini-2.0-flash: available but very low free quota
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash-lite"
    # Max (user, bot) history turns sent to Gemini per request.
    # Free-tier input-token quota is tight — keep this low (4–6) to avoid
    # hitting the per-minute token limit on back-to-back requests.
    # Raise to 10–20 when using a paid key.
    gemini_max_history_turns: int = 6

    # Zoho People
    zoho_base_url: str = "https://people.zoho.com"
    zoho_api_key: str = ""

    # App
    app_env: str = "development"
    log_level: str = "INFO"

    @field_validator("gemini_api_key")
    @classmethod
    def _validate_gemini_key(cls, v: str) -> str:
        """Warn clearly at startup if the key looks like a placeholder."""
        stripped = v.strip()
        if not stripped or stripped == "AIza..." or stripped.startswith("your-") or stripped == "REPLACE_WITH_YOUR_KEY":
            logger.warning(
                "GEMINI_API_KEY is missing or still a placeholder. "
                "Get a free key at https://aistudio.google.com/app/apikey "
                "and set GEMINI_API_KEY=<your-key> in your .env file."
            )
        return stripped


@lru_cache
def get_settings() -> Settings:
    return Settings()
