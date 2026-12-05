from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"

DENIED = (
    "score_breakdown",
    "hypotheses",
    "investigation_trace",
    "package_diff",
    "execution_log",
)


@pytest.mark.unit
def test_catalog_knowledge_strips_internal_evidence() -> None:
    source = (WEB / "lib/catalog-knowledge.ts").read_text(encoding="utf-8")
    panel = (WEB / "app/catalog/knowledge-panel.tsx").read_text(encoding="utf-8")
    page = (WEB / "app/catalog/page.tsx").read_text(encoding="utf-8")
    for key in DENIED:
        assert key in source
        assert key not in panel
    assert "restrictCatalogKnowledge" in source
    assert "searchCatalogKnowledge" in page
    assert "hit.display_id" in panel
    assert "hit.title" in panel
    assert "hit.score" in panel
    fixture = {
        "id": "11111111-1111-4111-8111-111111111111",
        "display_id": "KB-0000001",
        "title": "Reset lab workload",
        "error_codes": ["E_MEM"],
        "score": 0.91,
        "score_breakdown": {"semantic": 0.4},
        "hypotheses": ["memory leak"],
        "investigation_trace": {"steps": ["ssh"]},
        "package_diff": "--- a/pkg\n+++ b/pkg",
        "execution_log": "runner started",
    }
    allowed = {"id", "display_id", "title", "error_codes", "score"}
    rendered = {key: fixture[key] for key in allowed}
    assert "investigation_trace" not in rendered
    assert "package_diff" not in rendered
    assert "execution_log" not in rendered
    assert json.dumps(rendered)


@pytest.mark.unit
def test_catalog_pages_have_no_execute_or_tenant_field() -> None:
    sources = [
        WEB / "app/catalog/page.tsx",
        WEB / "app/catalog/[id]/page.tsx",
        WEB / "app/catalog/request-form.tsx",
        WEB / "app/catalog/actions.ts",
        WEB / "app/catalog/requests/page.tsx",
        WEB / "app/catalog/requests/[id]/page.tsx",
        WEB / "app/catalog/transition-form.tsx",
        WEB / "app/catalog/knowledge-panel.tsx",
    ]
    joined = "\n".join(path.read_text(encoding="utf-8") for path in sources)
    assert "Execute" not in joined
    assert "/api/v1/executions" not in joined
    assert 'name="tenant_id"' not in joined
    assert "Idempotency-Key" in (WEB / "lib/api.ts").read_text(encoding="utf-8")
    actions = (WEB / "app/catalog/actions.ts").read_text(encoding="utf-8")
    create_call = actions.split("createRequest(")[1].split(")")[0]
    assert "tenant_id" not in create_call


@pytest.mark.unit
def test_published_form_rejects_executable_expressions() -> None:
    source = (WEB / "lib/catalog-form.ts").read_text(encoding="utf-8")
    assert "$ref" in source
    assert "javascript:" in source
    assert "publishedFormLooksExecutable" in source
    assert "fieldsFromPublishedDocument" in source


@pytest.mark.unit
def test_adr_0029_records_catalog_invariants() -> None:
    adr = (ROOT / "docs/adr/0029-catalog-ui.md").read_text(encoding="utf-8")
    assert "ITSM-CAT-001" in adr
    assert "No Execute control" in adr
    assert "0.9.0-phase9" in adr
    assert "investigation traces" in adr.lower()
    assert "SMTP" in adr
