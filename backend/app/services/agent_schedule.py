from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def is_within_business_hours(configuration: dict, now: datetime | None = None) -> bool:
    if not configuration or configuration.get("always_open", False):
        return True
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    local_time = current_time.astimezone(
        ZoneInfo(configuration.get("timezone", "UTC"))
    )
    schedule = configuration.get("days", {}).get(
        local_time.strftime("%A").lower()
    )
    if not schedule or schedule.get("closed", False):
        return False

    opening = schedule["open"]
    closing = schedule["close"]
    opening_minutes = int(opening[:2]) * 60 + int(opening[3:])
    closing_minutes = int(closing[:2]) * 60 + int(closing[3:])
    current_minutes = local_time.hour * 60 + local_time.minute
    return opening_minutes <= current_minutes < closing_minutes
