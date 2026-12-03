from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"


@pytest.mark.unit
def test_sla_text_mapping_is_not_color_only() -> None:
    text = (WEB / "lib/sla.ts").read_text(encoding="utf-8")
    assert 'return "breached"' in text
    assert 'return "paused"' in text
    assert 'label: "Unknown"' in text
    assert "color-only" in text


@pytest.mark.unit
def test_desk_pages_have_no_execute_control() -> None:
    sources = [
        WEB / "app/desk/page.tsx",
        WEB / "app/desk/[id]/page.tsx",
        WEB / "app/desk/detail-forms.tsx",
        WEB / "app/desk/actions.ts",
        WEB / "app/desk/new-form.tsx",
        WEB / "components/app-shell.tsx",
    ]
    joined = "\n".join(path.read_text(encoding="utf-8") for path in sources)
    assert "Execute" not in joined
    assert "POST /executions" in (WEB / "app/desk/[id]/page.tsx").read_text(encoding="utf-8")
    assert "/api/v1/executions" not in joined


@pytest.mark.unit
def test_create_form_does_not_send_tenant_id() -> None:
    form = (WEB / "app/desk/new-form.tsx").read_text(encoding="utf-8")
    actions = (WEB / "app/desk/actions.ts").read_text(encoding="utf-8")
    api = (WEB / "lib/api.ts").read_text(encoding="utf-8")
    assert 'name="tenant_id"' not in form
    assert "tenant_id" not in actions.split("createIncident(")[1].split(")")[0]
    assert "delete copy.tenant_id" in api


@pytest.mark.unit
def test_adr_0026_records_no_execute_and_no_grafana() -> None:
    adr = (ROOT / "docs/adr/0026-product-ui.md").read_text(encoding="utf-8")
    assert "No Execute control" in adr
    assert "grafana" in adr.lower()
    assert "0.9.0-phase9" in adr
    assert "ITSM-DSK-001" in adr
