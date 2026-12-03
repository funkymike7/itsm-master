from __future__ import annotations

from datetime import UTC, datetime

import pytest

from itsm_api.modules.sla.calendar import business_elapsed


@pytest.mark.unit
def test_empty_calendar_is_wall_clock() -> None:
    start = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
    end = datetime(2026, 12, 2, 11, 0, tzinfo=UTC)
    assert business_elapsed(None, start, end) == 3600.0
    assert business_elapsed({"timezone": "UTC", "weekly": {}, "holidays": []}, start, end) == 3600.0


@pytest.mark.unit
def test_holiday_pauses_elapsed() -> None:
    start = datetime(2026, 12, 25, 10, 0, tzinfo=UTC)
    end = datetime(2026, 12, 25, 18, 0, tzinfo=UTC)
    calendar = {
        "timezone": "UTC",
        "weekly": {"thu": [["09:00", "17:00"]]},
        "holidays": ["2026-12-25"],
    }
    assert business_elapsed(calendar, start, end) == 0.0


@pytest.mark.unit
def test_weekly_window_counts_only_open_hours() -> None:
    start = datetime(2026, 12, 2, 8, 0, tzinfo=UTC)  # Wednesday
    end = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)
    calendar = {
        "timezone": "UTC",
        "weekly": {"wed": [["09:00", "17:00"]]},
        "holidays": [],
    }
    assert business_elapsed(calendar, start, end) == 8 * 3600.0
