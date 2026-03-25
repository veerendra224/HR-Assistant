"""Chat orchestrator — coordinates memory retrieval, agent execution, and persistence."""
from __future__ import annotations

from app.agents.hr_agent import HRAgent
from app.interfaces.memory import AbstractMemoryRepository


class ChatOrchestrator:
    def __init__(self, agent: HRAgent, memory: AbstractMemoryRepository) -> None:
        self._agent = agent
        self._memory = memory

    async def handle(self, user_id: str, conversation_id: str, message: str) -> str:
        history = await self._memory.get(conversation_id)
        response = await self._agent.run(user_id, message, history)
        await self._memory.save(conversation_id, message, response)
        return response
