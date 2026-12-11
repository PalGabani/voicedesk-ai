from typing import Literal

from pydantic import BaseModel, Field


class ConversationSummary(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)
    intent: str = Field(min_length=1, max_length=120)
    sentiment: Literal["positive", "neutral", "negative", "mixed"]
    resolution_status: Literal["resolved", "partially_resolved", "unresolved", "unknown"]
    escalation_required: bool
    escalation_reason: str | None = Field(default=None, max_length=2000)
    action_items: list[str] = Field(default_factory=list, max_length=20)
