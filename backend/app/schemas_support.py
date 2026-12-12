from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class CustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    external_id: str | None
    name: str
    email: EmailStr
    phone: str
    tags: list[str]
    created_at: datetime
    updated_at: datetime


class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    email: EmailStr
    phone: str = Field(default="", max_length=40)
    tags: list[str] = Field(default_factory=list, max_length=30)
    external_id: str | None = Field(default=None, max_length=120)


class CustomerPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    tags: list[str] | None = Field(default=None, max_length=30)
    external_id: str | None = Field(default=None, max_length=120)


class AppointmentCreate(BaseModel):
    customer_id: str
    starts_at: datetime
    duration_minutes: int = Field(default=30, ge=15, le=240)
    notes: str = Field(default="", max_length=2000)

    @field_validator("starts_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Appointment time must include a timezone")
        if value.astimezone(timezone.utc) <= datetime.now(timezone.utc):
            raise ValueError("Appointment time must be in the future")
        return value


class AppointmentStatusUpdate(BaseModel):
    status: Literal["booked", "cancelled", "completed"]


class AppointmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    customer_id: str
    conversation_id: str | None
    starts_at: datetime
    duration_minutes: int
    status: str
    notes: str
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
