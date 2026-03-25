"""Base class for all MCP-style tools."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict


class BaseTool(ABC):
    name: str = ""
    description: str = ""
    input_schema: Dict[str, Any] = {}

    @abstractmethod
    async def execute(self, params: Dict[str, Any]) -> Any:
        """Execute the tool and return a JSON-serialisable result."""
