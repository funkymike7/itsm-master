"""Business-time elapsed seconds from a calendar (timezone, weekly hours, holidays)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _parse_hhmm(raw: str, *, end: bool = False) -> tuple[int, int]:
    text = str(raw).strip()
    if text in {"24:00", "24:00:00"}:
        return (24, 0) if end else (0, 0)
    parts = text.split(":")
    return int(parts[0]), int(parts[1]) if len(parts) > 1 else 0


def _at(day: datetime, hhmm: str, tz: ZoneInfo, *, end: bool = False) -> datetime:
    hour, minute = _parse_hhmm(hhmm, end=end)
    base = datetime(day.year, day.month, day.day, tzinfo=tz)
    return base + timedelta(hours=hour, minutes=minute)


def business_elapsed(
    calendar: dict[str, Any] | None, start: datetime, end: datetime
) -> float:
    """Seconds of in-hours time between start and end. 24/7 if weekly is empty."""
    if end <= start:
        return 0.0
    if not calendar:
        return (end - start).total_seconds()
    tz_name = str(calendar.get("timezone") or "UTC")
    tz = ZoneInfo(tz_name)
    start_l = start.astimezone(tz)
    end_l = end.astimezone(tz)
    weekly = calendar.get("weekly") or {}
    holidays = {str(item) for item in (calendar.get("holidays") or [])}
    total = 0.0
    cursor = start_l
    guard = 0
    while cursor < end_l and guard < 400:
        guard += 1
        next_midnight = datetime(cursor.year, cursor.month, cursor.day, tzinfo=tz) + timedelta(
            days=1
        )
        day_end = min(end_l, next_midnight)
        iso = cursor.date().isoformat()
        if iso in holidays:
            cursor = day_end
            continue
        key = WEEKDAYS[cursor.weekday()]
        windows = weekly.get(key)
        if not weekly:
            total += (day_end - cursor).total_seconds()
        else:
            for window in windows or []:
                if not isinstance(window, (list, tuple)) or len(window) < 2:
                    continue
                lo = max(cursor, _at(cursor, str(window[0]), tz))
                hi = min(day_end, _at(cursor, str(window[1]), tz, end=True))
                if hi > lo:
                    total += (hi - lo).total_seconds()
        cursor = day_end
    return total


def due_at_wall(start: datetime, remaining_seconds: float) -> datetime:
    if start.tzinfo is None:
        start = start.replace(tzinfo=UTC)
    return start + timedelta(seconds=max(0.0, remaining_seconds))
