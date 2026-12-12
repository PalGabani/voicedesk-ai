from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ai.tools import TOOL_PARAMETERS

WEEKDAYS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
AVAILABLE_VOICES = {
    "marin",
    "pearl",
    "willow",
    "meridian",
    "vesper",
    "gleam",
    "ripple",
    "halo",
}


def _validate_permitted_tools(value: list[str] | None) -> list[str] | None:
    if value is None:
        return None
    unknown = sorted(set(value) - TOOL_PARAMETERS.keys())
    if unknown:
        raise ValueError(f"Unsupported tools: {', '.join(unknown)}")
    if len(value) != len(set(value)):
        raise ValueError("Permitted tools must not contain duplicates")
    return value


def _validate_business_hours(value: dict | None) -> dict | None:
    if value is None or value == {}:
        return value
    if set(value) - {"timezone", "days", "always_open"}:
        raise ValueError("Business hours support timezone, days, and always_open")
    if "always_open" in value and not isinstance(value["always_open"], bool):
        raise ValueError("always_open must be a boolean")
    days = value.get("days", {})
    if not isinstance(days, dict) or set(days) - WEEKDAYS:
        raise ValueError("Business hours days must use weekday names")
    for day, schedule in days.items():
        if not isinstance(schedule, dict) or set(schedule) - {"open", "close", "closed"}:
            raise ValueError(f"Invalid business hours schedule for {day}")
        if schedule.get("closed") is True:
            continue
        opening = schedule.get("open")
        closing = schedule.get("close")
        if not isinstance(opening, str) or not isinstance(closing, str):
            raise ValueError(f"Business hours for {day} need open and close times")
        if not (
            len(opening) == len(closing) == 5
            and opening[2] == closing[2] == ":"
            and opening[:2].isdigit()
            and opening[3:].isdigit()
            and closing[:2].isdigit()
            and closing[3:].isdigit()
        ):
            raise ValueError(f"Business hours for {day} must use HH:MM")
        open_minutes = int(opening[:2]) * 60 + int(opening[3:])
        close_minutes = int(closing[:2]) * 60 + int(closing[3:])
        if open_minutes >= 1440 or close_minutes > 1440 or open_minutes >= close_minutes:
            raise ValueError(f"Business hours for {day} must be a valid same-day range")
    timezone_name = value.get("timezone")
    if timezone_name is not None:
        if not isinstance(timezone_name, str) or len(timezone_name) > 64:
            raise ValueError("Business-hours timezone must be a valid timezone name")
        try:
            ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Business-hours timezone must be a valid timezone name") from exc
    return value


def _validate_escalation_rules(value: dict | None) -> dict | None:
    if value is None or value == {}:
        return value
    allowed = {"max_tool_failures", "escalate_on_low_confidence", "sensitive_keywords"}
    if set(value) - allowed:
        raise ValueError(f"Escalation rules support only: {', '.join(sorted(allowed))}")
    failures = value.get("max_tool_failures")
    if failures is not None and (not isinstance(failures, int) or not 1 <= failures <= 10):
        raise ValueError("max_tool_failures must be between 1 and 10")
    if "escalate_on_low_confidence" in value and not isinstance(
        value["escalate_on_low_confidence"], bool
    ):
        raise ValueError("escalate_on_low_confidence must be a boolean")
    keywords = value.get("sensitive_keywords")
    if keywords is not None and (
        not isinstance(keywords, list)
        or len(keywords) > 30
        or any(not isinstance(item, str) or not item.strip() or len(item) > 80 for item in keywords)
    ):
        raise ValueError("sensitive_keywords must be a list of up to 30 short phrases")
    return value


def _validate_knowledge_base_ids(value: list[str] | None) -> list[str] | None:
    if value is None:
        return value
    if len(value) != len(set(value)):
        raise ValueError("Knowledge base selection must not contain duplicates")
    if len(value) > 50:
        raise ValueError("An agent can use at most 50 knowledge bases")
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
    knowledge_base_ids: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("voice")
    @classmethod
    def validate_voice(cls, value: str) -> str:
        if value not in AVAILABLE_VOICES:
            raise ValueError("Voice is not available")
        return value

    @field_validator("permitted_tools")
    @classmethod
    def validate_tools(cls, value: list[str]) -> list[str]:
        _validate_permitted_tools(value)
        return value

    @field_validator("business_hours")
    @classmethod
    def validate_hours(cls, value: dict) -> dict:
        _validate_business_hours(value)
        return value

    @field_validator("escalation_rules")
    @classmethod
    def validate_escalation(cls, value: dict) -> dict:
        _validate_escalation_rules(value)
        return value

    @field_validator("knowledge_base_ids")
    @classmethod
    def validate_knowledge_bases(cls, value: list[str]) -> list[str]:
        _validate_knowledge_base_ids(value)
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
    knowledge_base_ids: list[str] | None = Field(default=None, max_length=50)

    @field_validator("voice")
    @classmethod
    def validate_voice(cls, value: str | None) -> str | None:
        if value is not None and value not in AVAILABLE_VOICES:
            raise ValueError("Voice is not available")
        return value

    @field_validator("permitted_tools")
    @classmethod
    def validate_tools(cls, value: list[str] | None) -> list[str] | None:
        return _validate_permitted_tools(value)

    @field_validator("business_hours")
    @classmethod
    def validate_hours(cls, value: dict | None) -> dict | None:
        return _validate_business_hours(value)

    @field_validator("escalation_rules")
    @classmethod
    def validate_escalation(cls, value: dict | None) -> dict | None:
        return _validate_escalation_rules(value)

    @field_validator("knowledge_base_ids")
    @classmethod
    def validate_knowledge_bases(cls, value: list[str] | None) -> list[str] | None:
        return _validate_knowledge_base_ids(value)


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
    knowledge_base_ids: list[str]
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
