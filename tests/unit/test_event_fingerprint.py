from __future__ import annotations

from datetime import UTC, datetime

import pytest

from itsm_api.modules.events.types import fingerprint, incoming_wins, payload_digest


@pytest.mark.unit
def test_fingerprint_is_stable_for_same_identity() -> None:
    kwargs = {
        "source": "synthetic_lab",
        "external_id": "alert-1",
        "event_class": "alert",
        "resource": {"identity": "ci-lab-workload"},
    }
    first = fingerprint(**kwargs)
    second = fingerprint(**kwargs)
    assert first == second
    assert len(first) == 64


@pytest.mark.unit
def test_fingerprint_changes_with_resource() -> None:
    base = {
        "source": "synthetic_lab",
        "external_id": "alert-1",
        "event_class": "alert",
        "resource": {"identity": "ci-lab-workload"},
    }
    other = {**base, "resource": {"identity": "ci-other"}}
    assert fingerprint(**base) != fingerprint(**other)


@pytest.mark.unit
def test_payload_digest_canonicalizes_key_order() -> None:
    assert payload_digest({"b": 1, "a": 2}) == payload_digest({"a": 2, "b": 1})


@pytest.mark.unit
def test_newer_observed_at_wins() -> None:
    earlier = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
    later = datetime(2026, 12, 2, 11, 0, tzinfo=UTC)
    assert incoming_wins(
        incoming_observed=later,
        existing_observed=earlier,
        incoming_status="cleared",
        existing_status="open",
    )
    assert not incoming_wins(
        incoming_observed=earlier,
        existing_observed=later,
        incoming_status="open",
        existing_status="cleared",
    )


@pytest.mark.unit
def test_equal_timestamp_clear_beats_open() -> None:
    stamp = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)
    assert incoming_wins(
        incoming_observed=stamp,
        existing_observed=stamp,
        incoming_status="cleared",
        existing_status="open",
    )
    assert not incoming_wins(
        incoming_observed=stamp,
        existing_observed=stamp,
        incoming_status="open",
        existing_status="cleared",
    )
