from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest

from itsm_api.modules.events.adapter import adapt_event_body
from itsm_api.modules.events.types import (
    EventValidationError,
    condition_fingerprint,
    fingerprint,
)

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
def test_ucem_aliases_do_not_change_unique_fingerprint() -> None:
    resource = {"identity": "ci-lab-db"}
    classic = fingerprint(
        source="synthetic_lab",
        external_id="alert-123",
        event_class="alert",
        resource=resource,
    )
    adapted = adapt_event_body(
        {
            "source": "synthetic_lab",
            "external_event_id": "alert-123",
            "event_class": "alert",
            "severity": "MAJOR",
            "short_description": "PostgreSQL connection exhaustion",
            "host": "db-prod-01",
            "instance": "customerdb",
            "metric": "Active connections",
            "metric_value": 198,
            "error_code": "53300",
            "resource": resource,
        }
    )
    assert adapted["external_id"] == "alert-123"
    assert adapted["summary"] == "PostgreSQL connection exhaustion"
    assert adapted["severity"] == "major"
    assert adapted["resource"] == resource
    assert adapted["labels"]["error_code"] == "53300"
    assert adapted["labels"]["host"] == "db-prod-01"
    assert adapted["metrics"]["value"] == 198
    assert (
        fingerprint(
            source=adapted["source"],
            external_id=adapted["external_id"],
            event_class=adapted["event_class"],
            resource=adapted["resource"],
        )
        == classic
    )


@pytest.mark.unit
def test_condition_fingerprint_excludes_external_id() -> None:
    kwargs = {
        "source": "synthetic_lab",
        "event_class": "alert",
        "resource": {"identity": "ci-lab-db"},
        "instance": "customerdb",
        "metric": "Active connections",
    }
    first = condition_fingerprint(**kwargs)
    second = condition_fingerprint(**kwargs)
    assert first == second
    assert first != fingerprint(
        source="synthetic_lab",
        external_id="alert-a",
        event_class="alert",
        resource={"identity": "ci-lab-db"},
    )
    other = condition_fingerprint(**{**kwargs, "metric": "Disk used"})
    assert other != first


@pytest.mark.unit
def test_unknown_severity_maps_to_info_and_keeps_source() -> None:
    adapted = adapt_event_body(
        {
            "source": "synthetic_lab",
            "external_id": "alert-1",
            "event_class": "alert",
            "severity": "UNKNOWN",
            "summary": "noise",
        }
    )
    assert adapted["severity"] == "info"
    assert adapted["extensions"]["source_severity"] == "UNKNOWN"


@pytest.mark.unit
def test_condition_state_normal_defaults_cleared() -> None:
    adapted = adapt_event_body(
        {
            "source": "synthetic_lab",
            "external_id": "alert-1",
            "event_class": "alert",
            "severity": "info",
            "summary": "recovered",
            "condition_state": "NORMAL",
        }
    )
    assert adapted["status"] == "cleared"


@pytest.mark.unit
def test_tenant_id_stripped_and_invalid_episode_rejected() -> None:
    adapted = adapt_event_body(
        {
            "tenant_id": "should-be-ignored",
            "source": "synthetic_lab",
            "external_id": "alert-1",
            "event_class": "alert",
            "severity": "minor",
            "summary": "lab",
        }
    )
    assert "tenant_id" not in adapted
    with pytest.raises(EventValidationError, match="episode_id"):
        adapt_event_body(
            {
                "source": "synthetic_lab",
                "external_id": "alert-1",
                "event_class": "alert",
                "severity": "minor",
                "summary": "lab",
                "episode_id": "not-a-uuid",
            }
        )
    episode = uuid4()
    with_episode = adapt_event_body(
        {
            "source": "synthetic_lab",
            "external_id": "alert-1",
            "event_class": "alert",
            "severity": "minor",
            "summary": "lab",
            "episode_id": str(episode),
        }
    )
    assert with_episode["episode_id"] == episode


@pytest.mark.unit
def test_adr_0045_records_freeze_and_no_execute() -> None:
    adr = (ROOT / "docs/adr/0045-ucem-event-adapter.md").read_text(encoding="utf-8")
    assert "0.9.0-phase9" in adr
    assert "condition_fingerprint" in adr
    assert "Execute" in adr
    assert "not certified" in adr.lower() or "unverified" in adr.lower()
