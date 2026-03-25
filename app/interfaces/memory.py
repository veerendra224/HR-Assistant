"""Abstract interface for conversation memory.

Swap implementations (dict → Redis → DynamoDB) by registering a
different class in container.py.  No other file needs to change.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Tuple


class AbstractMemoryRepository(ABC):
    @abstractmethod
    async def get(self, conversation_id: str) -> List[Tuple[str, str]]:
        """Return full turn history for *conversation_id*."""

    @abstractmethod
    async def save(self, conversation_id: str, user_msg: str, bot_msg: str) -> None:
        """Append a (user, bot) turn."""
