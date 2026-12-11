from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Conversation, UsageLog


def finish_conversation(
    db: Session,
    conversation: Conversation,
    outcome: str,
    first_response_latency_ms: int | None = None,
) -> Conversation:
    if conversation.ended_at is not None:
        return conversation
    ended_at = datetime.now(timezone.utc)
    started_at = conversation.started_at
    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)
    conversation.ended_at = ended_at
    conversation.duration_seconds = max(
        0,
        int((ended_at - started_at).total_seconds()),
    )
    conversation.status = "escalated" if conversation.status == "escalated" else outcome
    if first_response_latency_ms is not None:
        conversation.first_response_latency_ms = first_response_latency_ms
    cost = (
        conversation.duration_seconds
        / 60
        * get_settings().estimated_voice_cost_per_minute_usd
    )
    conversation.estimated_cost_usd = round(cost, 6)
    db.add(
        UsageLog(
            organization_id=conversation.organization_id,
            conversation_id=conversation.id,
            model=get_settings().openai_live_model,
            voice_seconds=conversation.duration_seconds,
            estimated_cost_usd=conversation.estimated_cost_usd,
        )
    )
    return conversation
