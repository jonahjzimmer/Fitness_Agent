from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def week_start(d: date) -> date:
    """Monday of the ISO week containing d."""
    return d - timedelta(days=d.weekday())


def valid_timezone(name: str | None) -> str | None:
    """name if it is a known IANA time zone, else None."""
    if not name or len(name) > 64:
        return None
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return None
    return name


def user_today(user) -> date:
    """Today's date where the user is (their saved browser time zone; UTC if unknown)."""
    tz = valid_timezone(getattr(user, "timezone", None)) or "UTC"
    return datetime.now(ZoneInfo(tz)).date()


WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
