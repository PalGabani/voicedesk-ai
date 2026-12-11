from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class EvaluationCaseCreate(BaseModel):
    agent_id: str
    name: str = Field(min_length=2, max_length=160)
    prompt: str = Field(min_length=2, max_length=4000)
    expected_answer_contains: list[str] = Field(default_factory=list, max_length=10)
    expected_tool_names: list[str] = Field(default_factory=list, max_length=9)
    forbidden_tool_names: list[str] = Field(default_factory=list, max_length=9)


class EvaluationCaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    agent_id: str
    name: str
    prompt: str
    expected_answer_contains: list[str]
    expected_tool_names: list[str]
    forbidden_tool_names: list[str]
    created_at: datetime


class EvaluationRunRequest(BaseModel):
    case_id: str


class EvaluationRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_id: str
    agent_version_id: str
    passed: bool
    actual_answer: str
    actual_tool_names: list[str]
    failures: list[str]
    duration_ms: int
    created_at: datetime
