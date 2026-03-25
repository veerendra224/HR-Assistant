"""Zoho People HTTP client.

Accepts base_url and api_key via constructor injection.
The fetch_leave method is currently stubbed — see the inline comment for
the production httpx implementation.
"""
from __future__ import annotations

from typing import Any, Dict

from app.exceptions.errors import ZohoClientError  # noqa: F401 — used in production httpx block below
from app.interfaces.zoho import AbstractZohoClient


class ZohoClient(AbstractZohoClient):
    def __init__(self, base_url: str, api_key: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key

    async def fetch_leave(self, user_id: str) -> Dict[str, Any]:
        """Fetch leave balance from Zoho People.

        Production: replace the stub with an actual httpx call:

            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{self._base_url}/api/v2/leave/balance",
                    params={"empId": user_id},
                    headers={"Authorization": f"Zoho-oauthtoken {self._api_key}"},
                    timeout=10,
                )
                if resp.status_code != 200:
                    raise ZohoClientError(f"Zoho API error {resp.status_code}")
                return resp.json()
        """
        # ── Stub — replace with real HTTP call above ──────────────────
        return {"user_id": user_id, "balance": 12}
