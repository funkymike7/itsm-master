"""Change forms UI: list/create/edit/detail, no execute, no tenant field."""

from __future__ import annotations

from pathlib import Path

import pytest

from itsm_api.modules.changes.states import TRANSITIONS

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"
CHANGES = WEB / "app/desk/changes"
ADR = ROOT / "docs/adr/0057-change-forms.md"


def _joined() -> str:
    paths = [
        CHANGES / "page.tsx",
        CHANGES / "new/page.tsx",
        CHANGES / "change-form.tsx",
        CHANGES / "actions.ts",
        CHANGES / "detail-forms.tsx",
        CHANGES / "queue-table.tsx",
        CHANGES / "[id]/page.tsx",
        CHANGES / "[id]/edit/page.tsx",
        WEB / "lib/api.ts",
        WEB / "lib/change-transitions.ts",
    ]
    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


@pytest.mark.unit
def test_changes_workspace_is_not_a_stub() -> None:
    page = (CHANGES / "page.tsx").read_text(encoding="utf-8")
    create = (CHANGES / "new/page.tsx").read_text(encoding="utf-8")
    detail = (CHANGES / "[id]/page.tsx").read_text(encoding="utf-8")
    edit = (CHANGES / "[id]/edit/page.tsx").read_text(encoding="utf-8")
    assert "StubWorkspacePage" not in page
    assert "StubWorkspacePage" not in create
    assert "StubWorkspacePage" not in detail
    assert "StubWorkspacePage" not in edit
    assert "listChanges" in page
    assert "Create change" in page
    assert "changes-empty" in (CHANGES / "queue-table.tsx").read_text(encoding="utf-8")
    assert "ChangeRecordForm" in create
    assert "Edit change" in detail
    assert 'mode="edit"' in edit
    assert "bg-primary" in page
    assert "text-primary-foreground" in page
    assert "bg-primary" in detail


@pytest.mark.unit
def test_change_forms_have_no_execute_or_tenant_field() -> None:
    joined = _joined()
    lowered = joined.lower()
    assert "Execute" not in joined
    assert "/api/v1/executions" not in joined
    assert 'name="tenant_id"' not in joined
    form = (CHANGES / "change-form.tsx").read_text(encoding="utf-8")
    actions = (CHANGES / "actions.ts").read_text(encoding="utf-8")
    api = (WEB / "lib/api.ts").read_text(encoding="utf-8")
    create_call = actions.split("createChange(")[1].split(")")[0]
    assert "tenant_id" not in create_call
    assert "Idempotency-Key" in api
    assert "If-Match" in api
    assert "export async function listChanges" in api
    assert "export async function createChange" in api
    assert "export async function patchChange" in api
    assert "/api/v1/changes" in api
    assert "Helix" not in form
    assert "theCandidate" not in lowered
    assert "Grafana" in detail_source()
    assert "executions API" in page_source()


def page_source() -> str:
    return (CHANGES / "page.tsx").read_text(encoding="utf-8")


def detail_source() -> str:
    return (CHANGES / "[id]/page.tsx").read_text(encoding="utf-8")


@pytest.mark.unit
def test_standard_requires_model_and_urgency_does_not_authorize() -> None:
    form = (CHANGES / "change-form.tsx").read_text(encoding="utf-8")
    actions = (CHANGES / "actions.ts").read_text(encoding="utf-8")
    helper = (WEB / "lib/change-transitions.ts").read_text(encoding="utf-8")
    assert "CHANGE_TYPES" in form
    assert '"standard"' in helper
    assert '"normal"' in helper
    assert '"emergency"' in helper
    assert "standardRequiresModel" in form
    assert "Standard changes require a documented change model." in actions
    assert "Urgency never bypasses authorization." in form
    assert "nextChangeStates" in helper
    assert 'target !== "authorized"' in helper
    assert "awaiting_approval" in helper
    for current, targets in TRANSITIONS.items():
        assert f"{current}:" in helper or f'"{current}"' in helper
        for target in targets:
            assert target in helper


@pytest.mark.unit
def test_adr_0057_records_change_form_invariants() -> None:
    adr = ADR.read_text(encoding="utf-8")
    assert "ITSM-CHG-002" in adr
    assert "ink-navy" in adr.lower() or "ink navy" in adr.lower()
    assert "#1f4e79" in adr
    assert "No Execute control" in adr
    assert "0.9.0-phase9" in adr
    assert "Not Phase 10" in adr
    assert "grafana" in adr.lower()
    assert "awaiting_approval" in adr
    assert "change_model" in adr
