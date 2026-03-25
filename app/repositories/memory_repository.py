"""In-process (dict-backed) memory repository — DEMO / TEST USE ONLY.

This implementation stores conversation state inside the process's own memory.
It is intentionally simple so the architecture is easy to understand.

IMPORTANT LIMITATIONS (not suitable for production):
  - State is lost on process restart.
  - Does not share state across multiple worker instances.
  - The FastAPI workers themselves are stateless; THIS class is the only
    stateful component and must be swapped out before going to production.

To switch to a production-grade, truly stateless backend:
  1. Create app/repositories/redis_memory_repository.py implementing
     AbstractMemoryRepository using aioredis.
  2. In app/core/container.py replace:
       memory = InProcessMemoryRepository()
     with:
       memory = RedisMemoryRepository(url=s.redis_url)
  No other file changes required.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from app.interfaces.memory import AbstractMemoryRepository

_DEFAULT_MAX_TURNS = 6  # keep last N (user, bot) pairs — free-tier token budget is tight


class InProcessMemoryRepository(AbstractMemoryRepository):
    """Demo repository backed by a plain Python dict.

    Keeps at most *max_turns* (user, bot) pairs per conversation to prevent
    unbounded context growth and excessive token usage.

    Use RedisMemoryRepository (or any AbstractMemoryRepository subclass) in
    production.  Swap location: app/core/container.py — one line change.
    """

    def __init__(self, max_turns: int = _DEFAULT_MAX_TURNS) -> None:
        self._store: Dict[str, List[Tuple[str, str]]] = {}
        self._max_turns = max_turns

    async def get(self, conversation_id: str) -> List[Tuple[str, str]]:
        return list(self._store.get(conversation_id, []))

    async def save(self, conversation_id: str, user_msg: str, bot_msg: str) -> None:
        turns = self._store.setdefault(conversation_id, [])
        turns.append((user_msg, bot_msg))
        # Trim oldest turns to stay within the cap
        if len(turns) > self._max_turns:
            self._store[conversation_id] = turns[-self._max_turns :]
