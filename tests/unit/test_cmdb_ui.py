"""Lab /cmdb create, edit, and detail forms. Not Grafana. No Execute."""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"
ADR = ROOT / "docs/adr/0059-cmdb-forms.md"


def _read(*parts: str) -> str:
    return WEB.joinpath(*parts).read_text(encoding="utf-8")


def _joined() -> str:
    paths = [
        WEB / "app/cmdb/page.tsx",
        WEB / "app/cmdb/new/page.tsx",
        WEB / "app/cmdb/[id]/page.tsx",
        WEB / "app/cmdb/[id]/edit/page.tsx",
        WEB / "app/cmdb/item-form.tsx",
        WEB / "app/cmdb/detail-forms.tsx",
        WEB / "app/cmdb/actions.ts",
        WEB / "lib/cmdb.ts",
        WEB / "lib/cmdb-session.tsx",
    ]
    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


@pytest.mark.unit
def test_cmdb_workspace_is_not_a_stub() -> None:
    page = _read("app/cmdb/page.tsx")
    create = _read("app/cmdb/new/page.tsx")
    detail = _read("app/cmdb/[id]/page.tsx")
    edit = _read("app/cmdb/[id]/edit/page.tsx")
    form = _read("app/cmdb/item-form.tsx")
    actions = _read("app/cmdb/actions.ts")
    api = _read("lib/api.ts")
    nav = _read("lib/nav-config.ts")
    assert "StubWorkspacePage" not in page
    assert "StubWorkspacePage" not in create
    assert "StubWorkspacePage" not in detail
    assert "StubWorkspacePage" not in edit
    assert "listCmdbItems" in page
    assert "cmdb-empty" in page
    assert "Create item" in page
    assert "CmdbItemForm" in create
    assert "CmdbItemForm" in edit
    assert "createCmdbItemAction" in form
    assert "updateCmdbItemAction" in form
    assert "createCmdbItem(" in actions
    assert "patchCmdbItem(" in actions
    assert "values: parsed.values" in actions
    assert "underline underline-offset-2" in page
    assert 'name="tenant_id"' not in form
    assert "tenant_id" not in actions.split("createCmdbItem(")[1].split(")")[0]
    assert "export async function createCmdbItem" in api
    assert "export async function patchCmdbItem" in api
    assert "export async function getCmdbItem" in api
    assert "/api/v1/cmdb/items" in api
    assert 'href: "/cmdb"' in nav
    assert "bg-primary" in page
    assert "text-primary-foreground" in page
    assert "Idempotency-Key" in api
    assert "If-Match" in api


@pytest.mark.unit
def test_cmdb_pages_have_no_execute_or_graph_vendor() -> None:
    joined = _joined()
    lowered = joined.lower()
    assert "Execute" not in joined
    assert "/api/v1/executions" not in joined
    assert 'name="tenant_id"' not in joined
    assert "recharts" not in lowered
    assert "cytoscape" not in lowered
    assert "grafana" in _read("app/cmdb/page.tsx").lower()
    assert "executions API" in _read("app/cmdb/page.tsx")
    assert "Helix" not in joined
    assert "theCandidate" not in lowered
    assert "bmc" not in lowered


@pytest.mark.unit
def test_cmdb_forms_cover_required_fields_and_stale_flag() -> None:
    form = _read("app/cmdb/item-form.tsx")
    detail = _read("app/cmdb/[id]/page.tsx")
    page = _read("app/cmdb/page.tsx")
    actions = _read("app/cmdb/actions.ts")
    types = _read("lib/cmdb.ts")
    assert 'name="name"' in form
    assert 'name="ci_class"' in form
    assert 'name="external_id"' in form
    assert "CI_CLASSES" in types
    assert "business_service" in types
    assert "cloud_resource" in types
    assert "linux_virtual_machine" in types
    assert "azure_container" in types
    assert "Linux virtual machine" in types
    assert "Lab device types" in types
    assert "CLASS_GROUPS" in form
    assert "ciClassLabel" in page
    assert "Inbound" in detail
    assert "Outbound" in detail
    assert "lifecycle=stale" in _read("app/cmdb/detail-forms.tsx")
    assert "MarkStaleForm" in detail
    assert "AddRelationshipForm" in detail
    assert "getCmdbImpact" in detail
    assert "createCmdbRelationship(" in actions
    assert "not deleted" in _read("app/cmdb/detail-forms.tsx").lower()


@pytest.mark.unit
def test_adr_0059_matches_ui_invariants() -> None:
    adr = ADR.read_text(encoding="utf-8")
    assert ADR.is_file()
    assert not (ROOT / "docs/adr/0057-cmdb-forms.md").exists()
    assert "ITSM-CMDB-002" in adr
    assert "ADR-0059" in adr
    assert "ADR-0058" in adr
    assert "ink-navy" in adr.lower() or "ink navy" in adr.lower()
    assert "0.9.0-phase9" in adr
    assert "grafana" in adr.lower()
    assert "No Execute control" in adr
    assert "Not Phase 10" in adr
    assert "stale" in adr.lower()
