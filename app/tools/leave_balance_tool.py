"""Tool: get_leave_balance — fetches remaining annual leave for an employee."""
from __future__ import annotations

from typing import Any, Dict

from app.services.leave_service import LeaveService
from app.tools.base import BaseTool


class LeaveBalanceTool(BaseTool):
    name = "get_leave_balance"
    description = "Get employee leave balance."  # short — every token counts on free tier
    input_schema = {
        "type": "object",
        "properties": {
            "user_id": {"type": "string", "description": "Employee ID"},
        },
        "required": ["user_id"],
    }

    def __init__(self, leave_service: LeaveService) -> None:
        self._service = leave_service  # injected

    async def execute(self, params: Dict[str, Any]) -> Any:
        return await self._service.get_balance(params["user_id"])
