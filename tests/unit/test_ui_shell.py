from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"


def _read(*parts: str) -> str:
    return (WEB.joinpath(*parts)).read_text(encoding="utf-8")


@pytest.mark.unit
def test_requester_only_hides_work_admin_noc() -> None:
    roles = _read("lib/roles.ts")
    assert '["service_desk", "noc", "engineer", "tenant_admin"]' in roles
    assert "canSeeWork" in roles
    assert "canSeeReporting" in roles
    nav = _read("lib/nav-config.ts")
    assert "canSeeWork(roles)" in nav
    assert 'href: "/desk"' in nav
    assert 'href: "/cmdb"' in nav
    assert 'href: "/catalog"' in nav
    assert 'href: "/knowledge"' in nav
    assert 'href: "/reports"' in nav
    assert 'href: "/admin"' in nav


@pytest.mark.unit
def test_shell_has_no_execute_and_mentions_grafana() -> None:
    sources = [
        WEB / "components/app-shell.tsx",
        WEB / "components/app-sidebar.tsx",
        WEB / "lib/nav-config.ts",
        WEB / "components/sign-in-wall.tsx",
    ]
    joined = "\n".join(path.read_text(encoding="utf-8") for path in sources)
    assert "Execute" not in joined
    assert "/api/v1/executions" not in joined
    assert "Not Grafana" in _read("components/app-shell.tsx")
    assert "not Grafana" in _read("components/sign-in-wall.tsx")
    assert "Not Grafana" in _read("app/reports/page.tsx") or "not Grafana" in _read(
        "app/reports/page.tsx",
    )


@pytest.mark.unit
def test_reporting_stub_is_not_grafana() -> None:
    text = _read("app/reports/page.tsx")
    assert "Grafana" in text
    assert "ITSM-CAT-001" not in text
    alias = _read("app/reporting/page.tsx")
    assert 'redirect("/reports")' in alias


@pytest.mark.unit
def test_chrome_forms_do_not_send_tenant_id() -> None:
    shell = _read("components/app-shell.tsx")
    sidebar = _read("components/app-sidebar.tsx")
    stubs = _read("lib/stub-page.tsx")
    assert 'name="tenant_id"' not in shell
    assert 'name="tenant_id"' not in sidebar
    assert 'name="tenant_id"' not in stubs
    assert "tenant_id" not in shell


@pytest.mark.unit
def test_stub_routes_exist() -> None:
    catalog = _read("app/catalog/page.tsx")
    requests = _read("app/catalog/requests/page.tsx")
    admin = _read("app/admin/page.tsx")
    knowledge = _read("app/knowledge/page.tsx")
    reports = _read("app/reports/page.tsx")
    cmdb = _read("app/cmdb/page.tsx")
    changes = _read("app/desk/changes/page.tsx")
    problems = _read("app/desk/problems/page.tsx")
    assert "StubWorkspacePage" not in catalog
    assert "StubWorkspacePage" not in requests
    assert "StubWorkspacePage" not in admin
    assert "StubWorkspacePage" not in knowledge
    assert "StubWorkspacePage" not in reports
    assert "StubWorkspacePage" not in cmdb
    assert "StubWorkspacePage" not in changes
    assert "StubWorkspacePage" not in problems
    assert "Execute" not in catalog
    assert "Execute" not in requests
    assert "Execute" not in admin
    assert "Execute" not in knowledge
    assert "Execute" not in reports
    assert "Execute" not in cmdb
    assert "Execute" not in changes
    assert "Execute" not in problems


@pytest.mark.unit
def test_tokens_are_plex_and_navy_without_card_shadow() -> None:
    css = _read("app/globals.css")
    assert "IBM Plex Sans" in css
    assert "IBM Plex Mono" in css
    assert "#1f4e79" in css
    assert "#f5f7fa" in css
    assert "#e4ecf4" in css
    assert "#0ea5e9" not in css
    assert "--sidebar: #1f4e79" in css
    shell = _read("components/app-shell.tsx")
    assert "bg-primary" in shell
    assert "text-primary-foreground" in shell
    sidebar = _read("components/app-sidebar.tsx")
    assert "NavIcon" in sidebar
    assert "<span>{item.label}</span>" in sidebar
    assert "recharts" not in shell.lower()
    assert "sparkline" not in shell.lower()
    card = _read("components/ui/card.tsx")
    assert "shadow-sm" not in card
    fonts = ROOT / "apps/web/public/fonts"
    assert (fonts / "IBMPlexSans-Regular.woff2").is_file()
    assert (fonts / "IBMPlexSans-SemiBold.woff2").is_file()
    assert (fonts / "IBMPlexMono-Regular.woff2").is_file()
    assert (fonts / "OFL.txt").is_file()


@pytest.mark.unit
def test_adr_0028_records_shell_invariants() -> None:
    adr = (ROOT / "docs/adr/0028-app-shell.md").read_text(encoding="utf-8")
    assert "ITSM-UI-001" in adr
    assert "sidebar" in adr.lower()
    assert "grafana" in adr.lower()
    assert "0.9.0-phase9" in adr
    assert "IBM Plex" in adr


@pytest.mark.unit
def test_home_is_not_a_metric_wall() -> None:
    home = _read("app/page.tsx")
    assert "Not a metric wall" in home
    assert "99.982" not in home
    assert "recharts" not in home.lower()
    assert "sparkline" not in home.lower()
    icons = _read("components/nav-icons.tsx")
    assert "QueueMark" in icons
    assert "Execute" not in icons


@pytest.mark.unit
def test_adr_0032_records_distinctive_chrome() -> None:
    adr = (ROOT / "docs/adr/0032-distinctive-chrome.md").read_text(encoding="utf-8")
    assert "ITSM-UI-003" in adr
    assert "sidebar" in adr.lower()
    assert "#1f4e79" in adr
    assert "#f5f7fa" in adr
    assert "grafana" in adr.lower()
    assert "0.9.0-phase9" in adr
    assert "not Phase 10" in adr
    assert "Execute" in adr
    assert "metric wall" in adr.lower()


@pytest.mark.unit
def test_adr_0031_records_same_palette() -> None:
    adr = (ROOT / "docs/adr/0031-shell-color.md").read_text(encoding="utf-8")
    assert "ITSM-UI-002" in adr
    assert "#1f4e79" in adr
    assert "second" in adr.lower()
    assert "grafana" in adr.lower()
    assert "0.9.0-phase9" in adr
    assert "not Phase 10" in adr
    assert "Execute" in adr
