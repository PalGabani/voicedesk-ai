from typing import Literal

from pydantic import BaseModel, Field


class ConversationStart(BaseModel):
    agent_id: str
    consent_given: bool


class ConversationStartResponse(BaseModel):
    conversation_id: str
    session_token: str
    max_call_duration: int


class VoiceConnectRequest(BaseModel):
    sdp: str = Field(min_length=100, max_length=65536)


class VoiceConnectResponse(BaseModel):
    provider_session_id: str
    answer_sdp: str
    model: str


class DelegationRequest(BaseModel):
    delegation_id: str = Field(min_length=1, max_length=100)
    latest_utterance: str = Field(min_length=1, max_length=4000)


class DelegationResponse(BaseModel):
    delegation_id: str
    content: str
    pending_action: dict | None = None
    end_session: bool = False


class ToolConfirmationResponse(BaseModel):
    delegation_id: str
    content: str
    result: dict


class ConversationMessageCreate(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12000)
    provider_event_id: str | None = Field(default=None, min_length=1, max_length=120)


class ConversationEnd(BaseModel):
    outcome: Literal["completed", "abandoned", "escalated", "failed"] = "completed"
    escalation_reason: str | None = Field(default=None, max_length=2000)
    first_response_latency_ms: int | None = Field(default=None, ge=0, le=300000)


class ToolExecuteRequest(BaseModel):
    call_id: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=2, max_length=80)
    arguments: dict


class ToolConfirmationRequest(BaseModel):
    action_token: str = Field(min_length=20, max_length=120)
