from app.core.config import get_settings
from app.models import Subscription


def create_default_subscription(organization_id: str) -> Subscription:
    settings = get_settings()
    return Subscription(
        organization_id=organization_id,
        plan_name="starter",
        status="active",
        voice_minutes_limit=settings.voice_minutes_monthly_limit,
        max_concurrent_sessions=settings.max_concurrent_voice_sessions,
        max_agents=settings.max_agents_per_organization,
        usage_alert_threshold_percent=settings.usage_alert_threshold_percent,
    )
