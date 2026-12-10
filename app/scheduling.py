"""Pure scheduling rules: slot generation and booking validation.

No network access here, so everything in this module is unit-testable.
"""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

Interval = tuple[datetime, datetime]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def is_valid_email(value: str) -> bool:
    value = value.strip()
    return len(value) <= 254 and bool(_EMAIL_RE.match(value))


def parse_local_datetime(value: str, tz: ZoneInfo) -> datetime:
    """Parse an ISO 8601 string. Naive values are interpreted in `tz`."""
    dt = datetime.fromisoformat(value.strip())
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def overlaps(start: datetime, end: datetime, busy: list[Interval]) -> bool:
    return any(start < busy_end and end > busy_start for busy_start, busy_end in busy)


def booking_window_error(
    start: datetime, now: datetime, min_notice_hours: int, max_days_ahead: int
) -> str | None:
    if start < now + timedelta(hours=min_notice_hours):
        return f"Meetings need at least {min_notice_hours} hours of notice."
    if start > now + timedelta(days=max_days_ahead):
        return f"Meetings can be booked at most {max_days_ahead} days ahead."
    return None


def is_on_grid(
    start: datetime, work_start_hour: int, work_end_hour: int, slot_minutes: int
) -> bool:
    """True if `start` is a valid slot: Mon-Fri, inside working hours, on the slot grid."""
    if start.weekday() >= 5:
        return False
    tz = start.tzinfo
    day_start = datetime.combine(start.date(), time(work_start_hour), tzinfo=tz)
    day_end = datetime.combine(start.date(), time(work_end_hour), tzinfo=tz)
    slot = timedelta(minutes=slot_minutes)
    if start < day_start or start + slot > day_end:
        return False
    return (start - day_start) % slot == timedelta(0)


def free_slots(
    busy: list[Interval],
    window_start: datetime,
    window_end: datetime,
    tz: ZoneInfo,
    work_start_hour: int,
    work_end_hour: int,
    slot_minutes: int,
) -> list[datetime]:
    """Return start times of free slots fully inside [window_start, window_end)."""
    slot = timedelta(minutes=slot_minutes)
    slots: list[datetime] = []
    day = window_start.astimezone(tz).date()
    last_day = window_end.astimezone(tz).date()

    while day <= last_day:
        if day.weekday() < 5:
            cursor = datetime.combine(day, time(work_start_hour), tzinfo=tz)
            day_end = datetime.combine(day, time(work_end_hour), tzinfo=tz)
            while cursor + slot <= day_end:
                end = cursor + slot
                if (
                    cursor >= window_start
                    and end <= window_end
                    and not overlaps(cursor, end, busy)
                ):
                    slots.append(cursor)
                cursor = end
        day += timedelta(days=1)

    return slots
