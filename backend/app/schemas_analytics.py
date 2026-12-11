from datetime import date

from pydantic import BaseModel


class DailyActivity(BaseModel):
    day: date
    conversations: int
    completed: int
    escalated: int


class AnalyticsOverview(BaseModel):
    period_days: int
    total_conversations: int
    active_conversations: int
    completed_conversations: int
    escalated_conversations: int
    failed_conversations: int
    average_duration_seconds: int
    average_first_response_latency_ms: int | None
    estimated_cost_usd: float
    tool_executions: int
    successful_tool_executions: int
    monthly_voice_seconds: int
    monthly_voice_limit_seconds: int
    daily_activity: list[DailyActivity]


class UsageSummary(BaseModel):
    month: date
    voice_seconds: int
    voice_limit_seconds: int
    estimated_cost_usd: float
