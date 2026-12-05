"""Selection actions for events and incidents."""

from __future__ import annotations

from pathlib import Path

import pytest

from itsm_api.modules.events.operator import (
    plan_operator_action,
    preserve_operator,
)
from itsm_api.modules.events.types import EventValidationError

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"


@pytest.mark.unit
def test_close_clears_an_open_event_and_is_idempotent() -> None:
    first = plan_operator_action(
        status="open",
        suppressed=False,
        extensions={},
        action="close",
        actor="user-1",
        now="2026-12-05T12:00:00+00:00",
    )
    assert first["status"] == "cleared"
    assert first["changed"] is True
    assert first["audit_action"] == "event.cleared"
    second = plan_operator_action(
        status="cleared",
        suppressed=False,
        extensions=first["extensions"],
        action="close",
        actor="user-1",
        now="2026-12-05T12:00:01+00:00",
    )
    assert second["changed"] is False


@pytest.mark.unit
def test_own_and_acknowledge_share_the_operator_record() -> None:
    owned = plan_operator_action(
        status="open",
        suppressed=False,
        extensions={},
        action="own",
        actor="user-1",
        now="2026-12-05T12:00:00+00:00",
    )
    assert owned["extensions"]["operator"]["owner"] == "user-1"
    again = plan_operator_action(
        status="open",
        suppressed=False,
        extensions=owned["extensions"],
        action="own",
        actor="user-1",
        now="2026-12-05T12:05:00+00:00",
    )
    assert again["changed"] is False
    acked = plan_operator_action(
        status="open",
        suppressed=False,
        extensions=owned["extensions"],
        action="acknowledge",
        actor="user-2",
        now="2026-12-05T12:06:00+00:00",
    )
    assert acked["extensions"]["operator"]["owner"] == "user-1"
    assert acked["extensions"]["operator"]["acknowledged_by"] == "user-2"
    repeat = plan_operator_action(
        status="open",
        suppressed=False,
        extensions=acked["extensions"],
        action="acknowledge",
        actor="user-3",
        now="2026-12-05T12:07:00+00:00",
    )
    assert repeat["changed"] is False
    assert repeat["extensions"]["operator"]["acknowledged_by"] == "user-2"


@pytest.mark.unit
def test_suppress_and_reject_unknown_action() -> None:
    planned = plan_operator_action(
        status="open",
        suppressed=False,
        extensions={},
        action="suppress",
        actor="user-1",
        now="2026-12-05T12:00:00+00:00",
    )
    assert planned["suppressed"] is True
    assert planned["audit_action"] == "event.suppressed"
    with pytest.raises(EventValidationError):
        plan_operator_action(
            status="open",
            suppressed=False,
            extensions={},
            action="delete",
            actor="user-1",
            now="2026-12-05T12:00:00+00:00",
        )


@pytest.mark.unit
def test_ingest_cannot_replace_an_operator() -> None:
    kept = preserve_operator(
        {"operator": {"owner": "user-1"}, "metric": "cpu"},
        {"operator": {"owner": "collector"}, "host": "app-01"},
    )
    assert kept["operator"]["owner"] == "user-1"
    assert kept["host"] == "app-01"
    assert kept["metric"] == "cpu"


@pytest.mark.unit
def test_queues_offer_checkboxes_and_actions() -> None:
    stream = (WEB / "app/noc/event-stream.tsx").read_text(encoding="utf-8")
    queue = (WEB / "app/desk/queue-table.tsx").read_text(encoding="utf-8")
    events = (WEB / "app/noc/actions.ts").read_text(encoding="utf-8")
    incidents = (WEB / "app/desk/actions.ts").read_text(encoding="utf-8")
    router = (ROOT / "apps/api/src/itsm_api/routers/events.py").read_text(encoding="utf-8")
    bar = (WEB / "components/selection-actions.tsx").read_text(encoding="utf-8")
    assert "disabled={locked}" in bar
    assert "count === 0" in bar
    assert "aria-label={choice.label}" in bar
    assert 'id="selection-action"' not in bar
    assert "Select all events on this page" in stream
    assert "Take ownership" in stream
    assert "Acknowledge" in stream
    assert "Suppress" in stream
    assert 'id: "close"' in stream
    assert "Select all incidents on this page" in queue
    assert "Take ownership" in queue
    assert 'id: "resolve"' in queue
    assert 'id: "close"' not in queue
    assert "Resolve needs a reason" in queue
    assert "needsReason: true" in queue
    assert "applyEventSelectionAction" in events
    assert "user.sub" not in events
    assert "applyIncidentSelectionAction" in incidents
    assert 'new Set(["own", "resolve", "cancel"])' in incidents
    assert '"resolved"' in incidents
    assert "Resolve needs a reason." in incidents
    assert '"close"' not in incidents
    assert "me.email?.trim() || me.sub" in incidents
    assert 'payload.pop("tenant_id", None)' in router
    assert 'payload.pop("owner", None)' in router
    assert "actor=user.sub" in router
    assert "/events/{event_id}/actions" in router
    contract = (ROOT / "packages/api-contracts/openapi.yaml").read_text(encoding="utf-8")
    assert "0.9.0-phase9" in contract
    assert "/events/{id}/actions" not in contract
    assert "/events/{event_id}/actions" not in contract
