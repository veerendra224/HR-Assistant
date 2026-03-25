"""Domain value objects and entities."""
from __future__ import annotations

from typing import List, Tuple

from pydantic import BaseModel, Field


class LeaveBalance(BaseModel):
    user_id: str
    balance: int = Field(..., ge=0, description="Remaining leave days")


# NOTE: ConversationHistory / ConversationTurn are reserved for a future
# Redis-backed memory repository that serialises turns to JSON.
# They are intentionally kept here for forward-compatibility.
class ConversationTurn(BaseModel):
    user_message: str
    bot_message: str


class ConversationHistory(BaseModel):
    conversation_id: str
    turns: List[ConversationTurn] = []

    def as_tuples(self) -> List[Tuple[str, str]]:
        return [(t.user_message, t.bot_message) for t in self.turns]
