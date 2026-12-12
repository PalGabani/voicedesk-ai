from datetime import date

from pydantic import BaseModel, Field


class DailyActivity(BaseModel):
    day: date
    conversations: int
    completed: int
    escalated: int


class TopIntent(BaseModel):
    intent: str
    conversations: int


class ModelUsage(BaseModel):
    model: str
    voice_seconds: int


class AnalyticsOverview(BaseModel):
    period_days: int
    total_conversations: int
    active_conversations: int
    completed_conversations: int
    escalated_conversations: int
    failed_conversations: int
    analyzed_conversations: int
    ai_resolution_rate_percent: float | None
    average_duration_seconds: int
    average_first_response_latency_ms: int | None
    estimated_cost_usd: float
    tool_executions: int
    successful_tool_executions: int
    monthly_voice_seconds: int
    monthly_voice_limit_seconds: int
    daily_activity: list[DailyActivity]
    top_intents: list[TopIntent]
    model_usage: list[ModelUsage]


class UsageSummary(BaseModel):
    month: date
    voice_seconds: int
    voice_limit_seconds: int
    estimated_cost_usd: float
    plan_name: str
    subscription_status: str
    agent_count: int
    agent_limit: int
    concurrent_session_limit: int
    alert_threshold_percent: int
    alert_state: str


class UsageAlertUpdate(BaseModel):
    threshold_percent: int = Field(ge=50, le=100)


class UsageAlertSettings(BaseModel):
    threshold_percent: int
