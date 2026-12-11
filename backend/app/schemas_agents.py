from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ai.tools import TOOL_PARAMETERS


def _validate_permitted_tools(value: list[str] | None) -> list[str] | None:
    if value is None:
        return None
    unknown = sorted(set(value) - TOOL_PARAMETERS.keys())
    if unknown:
        raise ValueError(f"Unsupported tools: {', '.join(unknown)}")
    if len(value) != len(set(value)):
        raise ValueError("Permitted tools must not contain duplicates")
    return value


class AgentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    language: str = Field(default="en", min_length=2, max_length=20)
    voice: str = Field(default="marin", max_length=40)
    speaking_rate: float = Field(default=1.0, ge=0.5, le=2.0)
    greeting: str = Field(default="Hello, how can I help you today?", max_length=2000)
    system_prompt: str = Field(
        default="You are a helpful customer support agent. Use approved knowledge and tools. "
        "Do not invent policies or customer data. Escalate when reliable information is unavailable.",
        min_length=10,
        max_length=12000,
    )
    fallback_text: str = Field(
        default="I don't have enough reliable information to answer that. I can arrange a follow-up.",
        max_length=2000,
    )
    business_hours: dict = Field(default_factory=dict)
    escalation_rules: dict = Field(default_factory=dict)
    permitted_tools: list[str] = Field(default_factory=lambda: ["search_knowledge_base"])
    max_call_duration: int = Field(default=1800, ge=60, le=7200)

    @field_validator("permitted_tools")
    @classmethod
    def validate_tools(cls, value: list[str]) -> list[str]:
        _validate_permitted_tools(value)
        return value


class AgentPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    language: str | None = Field(default=None, min_length=2, max_length=20)
    voice: str | None = Field(default=None, max_length=40)
    speaking_rate: float | None = Field(default=None, ge=0.5, le=2.0)
    greeting: str | None = Field(default=None, max_length=2000)
    system_prompt: str | None = Field(default=None, min_length=10, max_length=12000)
    fallback_text: str | None = Field(default=None, max_length=2000)
    business_hours: dict | None = None
    escalation_rules: dict | None = None
    permitted_tools: list[str] | None = None
    max_call_duration: int | None = Field(default=None, ge=60, le=7200)

    @field_validator("permitted_tools")
    @classmethod
    def validate_tools(cls, value: list[str] | None) -> list[str] | None:
        return _validate_permitted_tools(value)


class AgentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    name: str
    description: str
    language: str
    voice: str
    speaking_rate: float
    greeting: str
    system_prompt: str
    fallback_text: str
    business_hours: dict
    escalation_rules: dict
    permitted_tools: list[str]
    max_call_duration: int
    status: str
    active_version_id: str | None
    created_at: datetime
    updated_at: datetime


class AgentVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    agent_id: str
    version: int
    configuration: dict
    published_at: datetime


class AgentTestMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class AgentTestRequest(BaseModel):
    messages: list[AgentTestMessage] = Field(min_length=1, max_length=20)


class AgentTestResponse(BaseModel):
    reply: str
    model: str
