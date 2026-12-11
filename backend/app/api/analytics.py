from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.config import get_settings
from app.dependencies import AuthContext, DbSession, require_roles
from app.models import Conversation, ToolExecution, UsageLog
from app.schemas_analytics import AnalyticsOverview, DailyActivity, UsageSummary

router = APIRouter(prefix="/analytics", tags=["analytics"])
usage_router = APIRouter(prefix="/usage", tags=["usage"])
AnalyticsAuth = Annotated[
    AuthContext,
    Depends(require_roles("organization_admin", "support_manager")),
]


@router.get("/overview", response_model=AnalyticsOverview)
def get_analytics_overview(
    auth: AnalyticsAuth,
    db: DbSession,
    days: int = Query(default=7, ge=1, le=90),
) -> AnalyticsOverview:
    now = datetime.now(timezone.utc)
    start_day = (now - timedelta(days=days - 1)).date()
    period_start = datetime.combine(start_day, datetime.min.time(), tzinfo=timezone.utc)
    conversations = list(
        db.scalars(
            select(Conversation).where(
                Conversation.organization_id == auth.organization_id,
                Conversation.started_at >= period_start,
            )
        )
    )
    daily: dict[date, dict[str, int]] = defaultdict(
        lambda: {"conversations": 0, "completed": 0, "escalated": 0}
    )
    for conversation in conversations:
        counts = daily[conversation.started_at.date()]
        counts["conversations"] += 1
        if conversation.status == "completed":
            counts["completed"] += 1
        elif conversation.status == "escalated":
            counts["escalated"] += 1

    activity = [
        DailyActivity(day=start_day + timedelta(days=index), **daily[start_day + timedelta(days=index)])
        for index in range(days)
    ]
    ended = [item for item in conversations if item.ended_at is not None]
    latencies = [
        item.first_response_latency_ms
        for item in ended
        if item.first_response_latency_ms is not None
    ]
    month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    month_usage = list(
        db.scalars(
            select(UsageLog).where(
                UsageLog.organization_id == auth.organization_id,
                UsageLog.created_at >= month_start,
            )
        )
    )
    tool_executions = list(
        db.scalars(
            select(ToolExecution).where(
                ToolExecution.organization_id == auth.organization_id,
                ToolExecution.created_at >= period_start,
            )
        )
    )
    settings = get_settings()

    return AnalyticsOverview(
        period_days=days,
        total_conversations=len(conversations),
        active_conversations=sum(item.ended_at is None for item in conversations),
        completed_conversations=sum(item.status == "completed" for item in conversations),
        escalated_conversations=sum(item.status == "escalated" for item in conversations),
        failed_conversations=sum(item.status == "failed" for item in conversations),
        average_duration_seconds=(
            round(sum(item.duration_seconds for item in ended) / len(ended)) if ended else 0
        ),
        average_first_response_latency_ms=(
            round(sum(latencies) / len(latencies)) if latencies else None
        ),
        estimated_cost_usd=round(sum(item.estimated_cost_usd for item in month_usage), 6),
        tool_executions=len(tool_executions),
        successful_tool_executions=sum(item.status == "succeeded" for item in tool_executions),
        monthly_voice_seconds=sum(item.voice_seconds for item in month_usage),
        monthly_voice_limit_seconds=settings.voice_minutes_monthly_limit * 60,
        daily_activity=activity,
    )


@usage_router.get("", response_model=UsageSummary)
def get_usage_summary(auth: AnalyticsAuth, db: DbSession) -> UsageSummary:
    now = datetime.now(timezone.utc)
    month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    rows = list(
        db.scalars(
            select(UsageLog).where(
                UsageLog.organization_id == auth.organization_id,
                UsageLog.created_at >= month_start,
            )
        )
    )
    return UsageSummary(
        month=month_start.date(),
        voice_seconds=sum(item.voice_seconds for item in rows),
        voice_limit_seconds=get_settings().voice_minutes_monthly_limit * 60,
        estimated_cost_usd=round(sum(item.estimated_cost_usd for item in rows), 6),
    )
