from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"
ADMIN = WEB / "app/admin"


def _admin_sources() -> list[Path]:
    return [path for path in ADMIN.rglob("*") if path.suffix in {".ts", ".tsx"}]


@pytest.mark.unit
def test_admin_pages_have_no_execute_or_tenant_field() -> None:
    sources = _admin_sources()
    assert sources
    joined = "\n".join(path.read_text(encoding="utf-8") for path in sources)
    assert "Execute" not in joined
    assert "/api/v1/executions" not in joined
    assert 'name="tenant_id"' not in joined
    api = (WEB / "lib/api.ts").read_text(encoding="utf-8")
    assert "delete copy.tenant_id" in api
    assert "/api/v1/executions" not in api
    assert "export async function createTarget" not in api
    assert "export async function createConnector" not in api
    assert "/api/v1/targets/${id}/diagnostics" in api


@pytest.mark.unit
def test_admin_does_not_create_live_targets_or_users() -> None:
    actions = (ADMIN / "actions.ts").read_text(encoding="utf-8")
    api = (WEB / "lib/api.ts").read_text(encoding="utf-8")
    joined = actions + "\n" + api
    assert "createTarget" not in joined
    assert "createConnector" not in joined
    assert "/api/v1/users" not in joined
    assert "/api/v1/packages" not in actions
    assert "smtp" not in joined.lower()
    overview = (ADMIN / "page.tsx").read_text(encoding="utf-8")
    assert "LAB_USER_LEGEND" in overview
    assert "Keycloak" in overview


@pytest.mark.unit
def test_nested_admin_links_stay_in_admin_group() -> None:
    nav = (WEB / "lib/nav-config.ts").read_text(encoding="utf-8")
    assert 'id: "admin"' in nav
    for href in (
        "/admin/tenants",
        "/admin/connectors",
        "/admin/targets",
        "/admin/policies",
        "/admin/forms",
        "/admin/audit",
    ):
        assert f'href: "{href}"' in nav
    work = nav.split('id: "work"')[1].split('id: "operations"')[0]
    assert "/admin/" not in work
    roles = (WEB / "lib/roles.ts").read_text(encoding="utf-8")
    assert '["tenant_admin"]' in roles
    assert "canSeeAdmin" in roles
    assert 'href === "/admin"' in nav
    assert 'return pathname === "/admin"' in nav


@pytest.mark.unit
def test_test_connection_copy_is_not_authorization() -> None:
    forms = (ADMIN / "admin-forms.tsx").read_text(encoding="utf-8")
    connectors = (ADMIN / "connectors" / "[id]" / "page.tsx").read_text(encoding="utf-8")
    joined = forms + "\n" + connectors
    assert "not execute authorization" in joined
    assert "Test connection" in forms
    assert "Dry-run evaluate" in forms
    assert "publishedFormLooksExecutable" in (ADMIN / "actions.ts").read_text(encoding="utf-8")
    json_helper = (WEB / "lib/json-object.ts").read_text(encoding="utf-8")
    assert "delete value.tenant_id" in json_helper
    assert "ci-lab-workload" in json_helper


@pytest.mark.unit
def test_admin_is_not_a_stub() -> None:
    overview = (ADMIN / "page.tsx").read_text(encoding="utf-8")
    assert "StubWorkspacePage" not in overview
    assert "loadAdminPage" in overview
    assert (ADMIN / "tenants" / "page.tsx").is_file()
    assert (ADMIN / "connectors" / "page.tsx").is_file()
    assert (ADMIN / "targets" / "page.tsx").is_file()
    assert (ADMIN / "policies" / "page.tsx").is_file()
    assert (ADMIN / "forms" / "page.tsx").is_file()
    assert (ADMIN / "audit" / "page.tsx").is_file()
    knowledge = (WEB / "app/knowledge/page.tsx").read_text(encoding="utf-8")
    reports = (WEB / "app/reports/page.tsx").read_text(encoding="utf-8")
    reporting = (WEB / "app/reporting/page.tsx").read_text(encoding="utf-8")
    assert "StubWorkspacePage" not in knowledge
    assert "listKnowledgeArticles" in knowledge
    assert "StubWorkspacePage" not in reports
    assert "fetchLabReport" in reports
    assert 'redirect("/reports")' in reporting


@pytest.mark.unit
def test_phase_exit_openapi_compose_and_adr() -> None:
    openapi = (ROOT / "packages/api-contracts/openapi.yaml").read_text(encoding="utf-8")
    assert 'version: "0.9.0-phase9"' in openapi
    assert "/executions/live" not in openapi
    assert "  /users:" not in openapi
    assert "  /api/v1/users:" not in openapi
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    assert "grafana" not in compose.get("services", {})
    adr = (ROOT / "docs/adr/0030-admin-ui.md").read_text(encoding="utf-8")
    assert "ITSM-ADM-001" in adr
    assert "No Execute control" in adr
    assert "0.9.0-phase9" in adr
    assert "Keycloak" in adr
    assert "dry-run" in adr.lower()
    assert "not Phase 10" in adr
    rls = (ROOT / "tests/integration/test_rls_catalog.py").read_text(encoding="utf-8")
    assert "FORCE RLS" in rls
