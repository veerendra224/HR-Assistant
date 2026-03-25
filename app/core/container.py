"""Dependency-injection container.

All object construction happens here.  Swap any implementation by editing
only this file — no other module changes required.
"""
from __future__ import annotations

from app.agents.hr_agent import HRAgent
from app.core.config import get_settings
from app.integrations.zoho_client import ZohoClient
from app.mcp.registry import ToolRegistry
from app.orchestration.chat_orchestrator import ChatOrchestrator
from app.repositories.memory_repository import InProcessMemoryRepository
from app.services.leave_service import LeaveService
from app.tools.leave_balance_tool import LeaveBalanceTool


def build_orchestrator() -> ChatOrchestrator:
    """Wire the complete object graph and return a ChatOrchestrator."""
    s = get_settings()

    # ── Integrations ────────────────────────────────────────────────────
    zoho = ZohoClient(base_url=s.zoho_base_url, api_key=s.zoho_api_key)

    # ── Services ────────────────────────────────────────────────────────
    leave_svc = LeaveService(zoho_client=zoho)

    # ── Tools ───────────────────────────────────────────────────────────
    tools = [LeaveBalanceTool(leave_service=leave_svc)]

    # ── MCP Registry ────────────────────────────────────────────────────
    registry = ToolRegistry(tools=tools)

    # ── Agent ───────────────────────────────────────────────────────────
    agent = HRAgent(registry=registry)

    # ── Memory  (swap → RedisMemoryRepository here for production) ──────
    memory = InProcessMemoryRepository(max_turns=s.gemini_max_history_turns)

    return ChatOrchestrator(agent=agent, memory=memory)
