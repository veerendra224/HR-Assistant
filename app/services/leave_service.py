"""Leave domain service.

Wraps the Zoho client behind a domain-friendly interface.
The Zoho client is injected at construction time.
"""
from __future__ import annotations

from typing import Any, Dict

from app.domain.models import LeaveBalance
from app.interfaces.zoho import AbstractZohoClient


class LeaveService:
    def __init__(self, zoho_client: AbstractZohoClient) -> None:
        self._client = zoho_client  # injected — never self-created

    async def get_balance(self, user_id: str) -> Dict[str, Any]:
        data = await self._client.fetch_leave(user_id)
        try:
            balance = data["balance"]
        except KeyError as exc:
            raise KeyError(
                f"Zoho response for user '{user_id}' missing expected 'balance' key. "
                f"Got keys: {list(data.keys())}"
            ) from exc
        # Validate via domain model (raises ValidationError if balance < 0 or wrong type)
        validated = LeaveBalance(user_id=user_id, balance=balance)
        return {"balance": validated.balance}
