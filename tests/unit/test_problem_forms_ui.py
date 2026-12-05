"""Problem list/create/edit/detail forms: ink-navy chrome, no Execute."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"
ADR = ROOT / "docs/adr/0058-problem-forms.md"
PAGES = [
    WEB / "app/desk/problems/page.tsx",
    WEB / "app/desk/problems/new/page.tsx",
    WEB / "app/desk/problems/[id]/page.tsx",
    WEB / "app/desk/problems/new-form.tsx",
    WEB / "app/desk/problems/detail-forms.tsx",
    WEB / "app/desk/problems/actions.ts",
]


def _joined() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in PAGES)


@pytest.mark.unit
def test_problem_workspace_replaces_stub() -> None:
    queue = (WEB / "app/desk/problems/page.tsx").read_text(encoding="utf-8")
    create = (WEB / "app/desk/problems/new/page.tsx").read_text(encoding="utf-8")
    detail = (WEB / "app/desk/problems/[id]/page.tsx").read_text(encoding="utf-8")
    api = (WEB / "lib/api.ts").read_text(encoding="utf-8")
    states = (WEB / "lib/problem-states.ts").read_text(encoding="utf-8")
    assert "StubWorkspacePage" not in queue
    assert "StubWorkspacePage" not in create
    assert "StubWorkspacePage" not in detail
    assert "listProblems" in queue
    assert "Create problem" in queue
    assert 'data-testid="problems-empty"' in queue
    assert "bg-primary" in queue
    assert "text-primary-foreground" in queue
    assert "NewProblemForm" in create
    assert "EditProblemForm" in detail
    assert "ProblemTransitionForm" in detail
    assert "export async function listProblems" in api
    assert "export async function createProblem" in api
    assert "export async function patchProblem" in api
    assert '"Idempotency-Key"' in api
    assert "ifMatchHeader" in api
    assert "/api/v1/problems" in api
    assert "known_error" in states
    assert "problemTransitionNeedsCause" in states


@pytest.mark.unit
def test_problem_forms_have_no_execute_or_tenant_field() -> None:
    joined = _joined()
    lowered = joined.lower()
    assert "Execute" not in joined
    assert "/api/v1/executions" not in joined
    assert 'name="tenant_id"' not in joined
    assert "Helix" not in joined
    assert "thecandidate" not in lowered
    assert "grafana" not in lowered
    actions = (WEB / "app/desk/problems/actions.ts").read_text(encoding="utf-8")
    create_call = actions.split("createProblem(")[1].split(")")[0]
    assert "tenant_id" not in create_call
    queue = (WEB / "app/desk/problems/page.tsx").read_text(encoding="utf-8")
    assert "executions API" in queue
    create = (WEB / "app/desk/problems/new/page.tsx").read_text(encoding="utf-8")
    assert "executions API" in create
    assert "Tenant is not a form field" in create


@pytest.mark.unit
def test_problem_client_state_machine_matches_api() -> None:
    states = (WEB / "lib/problem-states.ts").read_text(encoding="utf-8")
    assert '"identified"' in states
    assert '"assessing"' in states
    assert '"investigating"' in states
    assert '"known_error"' in states
    assert '"corrective_action_planned"' in states
    assert '"resolved"' in states
    assert '"closed"' in states
    assert "problemTransitionNeedsReason" in states
    assert "problemTransitionNeedsCause" in states
    form = (WEB / "app/desk/problems/detail-forms.tsx").read_text(encoding="utf-8")
    actions = (WEB / "app/desk/problems/actions.ts").read_text(encoding="utf-8")
    assert "problemTransitionNeedsCause" in form
    assert "Confirmed cause is required to record a known error." in actions


@pytest.mark.unit
def test_adr_0058_records_problem_form_invariants() -> None:
    adr = ADR.read_text(encoding="utf-8")
    assert "ADR-0058" in adr
    assert "ITSM-PRB-002" in adr
    assert "ink-navy" in adr.lower() or "ink navy" in adr.lower()
    assert "0.9.0-phase9" in adr
    assert "grafana" in adr.lower()
    assert "No Execute control" in adr
    assert "not phase 10" in adr.lower()
    assert "Change remains a stub" in adr or "Changes stay a stub" in adr
