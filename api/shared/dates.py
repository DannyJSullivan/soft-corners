"""Days, for people in every time zone."""

from datetime import UTC, date, datetime, timedelta


def is_future(day: date, now: datetime) -> bool:
    """Whether the day has not begun anywhere yet. The server doesn't know which time zone someone is in."""
    return day > (now.astimezone(UTC) + timedelta(hours=14)).date()
