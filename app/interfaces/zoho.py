"""Abstract interface for the Zoho People integration."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict


class AbstractZohoClient(ABC):
    @abstractmethod
    async def fetch_leave(self, user_id: str) -> Dict[str, Any]:
        """Return raw leave data for *user_id* from Zoho People."""
