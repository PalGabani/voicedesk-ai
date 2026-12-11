from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class CustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: EmailStr
    phone: str
    tags: list[str]
    created_at: datetime


class TicketCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=240)
    description: str = Field(min_length=3, max_length=10000)
    category: str = Field(default="general", min_length=2, max_length=80)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    customer_id: str | None = None
    conversation_id: str | None = None


class TicketPatch(BaseModel):
    subject: str | None = Field(default=None, min_length=3, max_length=240)
    description: str | None = Field(default=None, min_length=3, max_length=10000)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    status: Literal["open", "assigned", "in_progress", "resolved", "closed"] | None = None
    assignee_id: str | None = None


class TicketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    ticket_number: str
    customer_id: str | None
    conversation_id: str | None
    subject: str
    category: str
    priority: str
    source: str
    description: str
    status: str
    assignee_id: str | None
    created_at: datetime
    updated_at: datetime


class TicketCommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=6000)
    is_internal: bool = True


class TicketCommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    author_id: str
    body: str
    is_internal: bool
    created_at: datetime


class TicketDetail(TicketRead):
    comments: list[TicketCommentRead]


class ConversationMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    content: str
    provider_event_id: str | None
    created_at: datetime


class ToolExecutionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tool_name: str
    status: str
    result: dict | None
    error_message: str | None
    latency_ms: int | None
    created_at: datetime


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    agent_id: str
    agent_version_id: str | None
    customer_id: str | None
    status: str
    started_at: datetime
    ended_at: datetime | None
    duration_seconds: int
    summary: str | None
    intent: str | None
    sentiment: str | None
    resolution_status: str | None
    escalation_required: bool
    escalation_reason: str | None
    action_items: list[str]
    first_response_latency_ms: int | None
    estimated_cost_usd: float


class ConversationDetail(ConversationRead):
    messages: list[ConversationMessageRead]
    tool_executions: list[ToolExecutionRead]
