"""MCP-compatible tool registry.

Provides name-based tool lookup and schema introspection.
All tools are injected at construction time — nothing is self-created.
"""
from __future__ import annotations

from typing import Dict, List

from app.exceptions.errors import ToolNotFoundError
from app.tools.base import BaseTool


class ToolRegistry:
    def __init__(self, tools: List[BaseTool]) -> None:
        self._tools: Dict[str, BaseTool] = {t.name: t for t in tools}

    def get(self, name: str) -> BaseTool:
        tool = self._tools.get(name)
        if tool is None:
            raise ToolNotFoundError(f"Tool '{name}' not registered.")
        return tool

    def has_tool(self, name: str) -> bool:
        """Return True if a tool with this name is registered."""
        return name in self._tools

    def get_input_schema(self, name: str) -> Dict:
        """Return the input_schema for a named tool, or empty dict if not found."""
        tool = self._tools.get(name)
        return tool.input_schema if tool is not None else {}

    def list_tools(self) -> List[Dict]:
        return [
            {"name": t.name, "description": t.description, "input_schema": t.input_schema}
            for t in self._tools.values()
        ]
