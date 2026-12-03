"""In-process rate limiter buckets (D74)."""

from __future__ import annotations

import pytest

from itsm_api.modules.security.ratelimit import allow, reset_rate_limiter


@pytest.mark.unit
def test_post_bucket_trips_then_resets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ITSM_RATE_LIMIT_POST", "2")
    monkeypatch.setenv("ITSM_RATE_LIMIT_GET", "2")
    reset_rate_limiter()
    ok1, _ = allow("tenant-a", "sub-1", "POST")
    ok2, _ = allow("tenant-a", "sub-1", "POST")
    ok3, retry = allow("tenant-a", "sub-1", "POST")
    assert ok1 is True
    assert ok2 is True
    assert ok3 is False
    assert retry >= 1
    other, _ = allow("tenant-a", "sub-2", "POST")
    assert other is True
    get_ok, _ = allow("tenant-a", "sub-1", "GET")
    assert get_ok is True
    reset_rate_limiter()
    again, _ = allow("tenant-a", "sub-1", "POST")
    assert again is True
