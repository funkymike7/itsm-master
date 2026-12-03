from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from itsm_api.modules.events.types import maintenance_matches, should_correlate


@pytest.mark.unit
def test_should_correlate_same_identity() -> None:
    assert should_correlate(
        identity="ci-a",
        peer_identity="ci-a",
        topology=set(),
        key="",
        peer_key="",
    )


@pytest.mark.unit
def test_should_correlate_explicit_key() -> None:
    assert should_correlate(
        identity="ci-a",
        peer_identity="ci-b",
        topology=set(),
        key="storm-1",
        peer_key="storm-1",
    )
    assert not should_correlate(
        identity="ci-a",
        peer_identity="ci-b",
        topology=set(),
        key="storm-1",
        peer_key="storm-2",
    )


@pytest.mark.unit
def test_should_correlate_topology_either_direction() -> None:
    assert should_correlate(
        identity="app",
        peer_identity="workload",
        topology={"app"},
        key="",
        peer_key="",
        peer_topology={"workload", "app"},
    )
    assert should_correlate(
        identity="workload",
        peer_identity="app",
        topology={"workload", "app"},
        key="",
        peer_key="",
        peer_topology={"app"},
    )


@pytest.mark.unit
def test_should_not_correlate_sibling_without_edge() -> None:
    assert not should_correlate(
        identity="ci-b",
        peer_identity="ci-c",
        topology={"ci-b", "ci-a"},
        key="",
        peer_key="",
        peer_topology={"ci-c"},
    )


@pytest.mark.unit
def test_maintenance_matches_ci_and_service_window() -> None:
    start = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)
    end = start + timedelta(hours=2)
    inside = start + timedelta(minutes=30)
    outside = end + timedelta(minutes=1)
    assert maintenance_matches(
        scope_type="ci",
        scope_id="ci-a",
        identity="ci-a",
        service_id="svc-a",
        observed_at=inside,
        starts_at=start,
        ends_at=end,
    )
    assert not maintenance_matches(
        scope_type="ci",
        scope_id="ci-a",
        identity="ci-b",
        service_id="svc-a",
        observed_at=inside,
        starts_at=start,
        ends_at=end,
    )
    assert maintenance_matches(
        scope_type="service",
        scope_id="svc-a",
        identity="ci-b",
        service_id="svc-a",
        observed_at=inside,
        starts_at=start,
        ends_at=end,
    )
    assert not maintenance_matches(
        scope_type="ci",
        scope_id="ci-a",
        identity="ci-a",
        service_id="svc-a",
        observed_at=outside,
        starts_at=start,
        ends_at=end,
    )
