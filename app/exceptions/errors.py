"""Application-level exception hierarchy."""
from __future__ import annotations


class HRAssistantError(Exception):
    """Base for all application errors."""


class ZohoClientError(HRAssistantError):
    """Raised when the Zoho People API call fails."""


class ToolNotFoundError(HRAssistantError):
    """Raised when an unknown tool name is requested."""


class MemoryRepositoryError(HRAssistantError):
    """Raised on memory-backend failures."""
