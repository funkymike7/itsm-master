from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps/web"
KNOWLEDGE = WEB / "app/knowledge"


def _joined() -> str:
    paths = [
        KNOWLEDGE / "page.tsx",
        KNOWLEDGE / "knowledge-search.tsx",
        KNOWLEDGE / "[id]" / "page.tsx",
        WEB / "lib/api.ts",
    ]
    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


@pytest.mark.unit
def test_knowledge_workspace_is_not_a_stub() -> None:
    page = (KNOWLEDGE / "page.tsx").read_text(encoding="utf-8")
    detail = (KNOWLEDGE / "[id]" / "page.tsx").read_text(encoding="utf-8")
    search = (KNOWLEDGE / "knowledge-search.tsx").read_text(encoding="utf-8")
    assert "StubWorkspacePage" not in page
    assert "listKnowledgeArticles" in page
    assert "searchKnowledge" in page
    assert "getKnowledgeArticle" in detail
    assert 'name="q"' in search
    assert 'name="platform"' in search
    assert 'value="windows"' in search
    assert 'value="linux"' in search
    assert 'value="kubernetes"' in search
    assert 'value="network"' in search
    assert 'value="database"' in search
    assert 'value="iseries"' in search
    assert 'value="middleware"' in search
    assert 'value="application"' in search
    assert 'value="azure"' in search
    assert 'value="aws"' in search
    assert "KB-WIN-0001" in page
    assert "KB-LNX-0001" in page
    assert "KB-K8S-0001" in page
    assert "KB-NET-0001" in page
    assert "KB-DB-0001" in page
    assert "KB-ISE-0001" in page
    assert "KB-MDW-0001" in page
    assert "KB-APP-0001" in page
    assert "KB-AZU-0001" in page
    assert "KB-AWS-0001" in page
    assert "certified Microsoft" in page
    assert "distro runbooks" in page
    assert "Kubernetes runbooks" in page
    assert "vendor runbooks" in page
    assert "Operational Intelligence error catalogs" in page
    assert "IBM i is not certified" in page
    assert "executions API" in page
    assert "Synthetic lab knowledge" in detail


@pytest.mark.unit
def test_knowledge_pages_have_no_execute_or_tenant_field() -> None:
    joined = _joined()
    assert "Execute" not in joined
    assert "/api/v1/executions" not in joined
    assert 'name="tenant_id"' not in joined
    api = (WEB / "lib/api.ts").read_text(encoding="utf-8")
    assert "export async function listKnowledgeArticles" in api
    assert "export async function getKnowledgeArticle" in api
    assert "platform" in api.split("export async function searchKnowledge")[1].split(
        "export async function listInvestigations"
    )[0]


@pytest.mark.unit
def test_adr_0038_records_windows_corpus() -> None:
    adr = (ROOT / "docs/adr/0038-windows-knowledge-corpus.md").read_text(encoding="utf-8")
    assert "ITSM-KNW-003" in adr
    assert "KB-WIN-0001" in adr
    assert "200" in adr
    assert "0.9.0-phase9" in adr
    assert "Execute" in adr
    assert "not Phase 10" in adr
    assert "Microsoft" in adr
    assert "grafana" not in adr.lower() or "Not Grafana" in adr


@pytest.mark.unit
def test_adr_0039_records_linux_corpus() -> None:
    adr = (ROOT / "docs/adr/0039-linux-knowledge-corpus.md").read_text(encoding="utf-8")
    assert "ITSM-KNW-004" in adr
    assert "KB-LNX-0001" in adr
    assert "200" in adr
    assert "0.9.0-phase9" in adr
    assert "Execute" in adr
    assert "not Phase 10" in adr
    assert "distro" in adr.lower()
    assert "grafana" not in adr.lower() or "Not Grafana" in adr


@pytest.mark.unit
def test_adr_0040_records_kubernetes_corpus() -> None:
    adr = (ROOT / "docs/adr/0040-kubernetes-knowledge-corpus.md").read_text(encoding="utf-8")
    assert "ITSM-KNW-005" in adr
    assert "KB-K8S-0001" in adr
    assert "200" in adr
    assert "0.9.0-phase9" in adr
    assert "Execute" in adr
    assert "not Phase 10" in adr
    assert "not certified kubernetes" in adr.lower()
    assert "grafana" not in adr.lower() or "Not Grafana" in adr


@pytest.mark.unit
def test_adr_0041_records_network_corpus() -> None:
    adr = (ROOT / "docs/adr/0041-network-knowledge-corpus.md").read_text(encoding="utf-8")
    assert "ITSM-KNW-006" in adr
    assert "KB-NET-0001" in adr
    assert "200" in adr
    assert "0.9.0-phase9" in adr
    assert "Execute" in adr
    assert "not Phase 10" in adr
    assert "not certified vendor" in adr.lower()
    assert "grafana" not in adr.lower() or "Not Grafana" in adr


@pytest.mark.unit
def test_adr_0042_records_database_corpus() -> None:
    adr = (ROOT / "docs/adr/0042-database-knowledge-corpus.md").read_text(encoding="utf-8")
    assert "ITSM-KNW-007" in adr
    assert "KB-DB-0001" in adr
    assert "200" in adr
    assert "0.9.0-phase9" in adr
    assert "Execute" in adr
    assert "not Phase 10" in adr
    assert "not certified vendor" in adr.lower()
    assert "grafana" not in adr.lower() or "Not Grafana" in adr


@pytest.mark.unit
def test_adr_0043_records_iseries_corpus() -> None:
    adr = (ROOT / "docs/adr/0043-iseries-knowledge-corpus.md").read_text(encoding="utf-8")
    assert "ITSM-KNW-008" in adr
    assert "KB-ISE-0001" in adr
    assert "200" in adr
    assert "0.9.0-phase9" in adr
    assert "Execute" in adr
    assert "not Phase 10" in adr
    assert "ibm i is not certified" in adr.lower()
    assert "grafana" not in adr.lower() or "Not Grafana" in adr


@pytest.mark.unit
def test_adr_0044_records_middleware_corpus() -> None:
    adr = (ROOT / "docs/adr/0044-middleware-knowledge-corpus.md").read_text(encoding="utf-8")
    assert "ITSM-KNW-009" in adr
    assert "KB-MDW-0001" in adr
    assert "200" in adr
    assert "0.9.0-phase9" in adr
    assert "Execute" in adr
    assert "not Phase 10" in adr
    assert "not certified vendor" in adr.lower()
    assert "grafana" not in adr.lower() or "Not Grafana" in adr


@pytest.mark.unit
def test_adr_0046_records_application_corpus() -> None:
    adr = (ROOT / "docs/adr/0046-application-knowledge-corpus.md").read_text(encoding="utf-8")
    assert "ITSM-KNW-010" in adr
    assert "KB-APP-0001" in adr
    assert "200" in adr
    assert "0.9.0-phase9" in adr
    assert "Execute" in adr
    assert "not Phase 10" in adr
    assert "not certified vendor" in adr.lower()
    assert "operational intelligence" in adr.lower()
    assert "error catalog" in adr.lower()
    assert "grafana" not in adr.lower() or "Not Grafana" in adr


@pytest.mark.unit
def test_adr_0048_records_azure_corpus() -> None:
    adr = (ROOT / "docs/adr/0048-azure-knowledge-corpus.md").read_text(encoding="utf-8")
    assert "ITSM-KNW-011" in adr
    assert "KB-AZU-0001" in adr
    assert "200" in adr
    assert "0.9.0-phase9" in adr
    assert "Execute" in adr
    assert "not Phase 10" in adr
    assert "not certified vendor" in adr.lower()
    assert "operational intelligence" in adr.lower()
    assert "error catalog" in adr.lower()
    assert "grafana" not in adr.lower() or "Not Grafana" in adr


@pytest.mark.unit
def test_adr_0051_records_aws_corpus() -> None:
    adr = (ROOT / "docs/adr/0051-aws-knowledge-corpus.md").read_text(encoding="utf-8")
    assert "ITSM-KNW-012" in adr
    assert "KB-AWS-0001" in adr
    assert "200" in adr
    assert "0.9.0-phase9" in adr
    assert "Execute" in adr
    assert "not Phase 10" in adr
    assert "not certified vendor" in adr.lower()
    assert "operational intelligence" in adr.lower()
    assert "error catalog" in adr.lower()
    assert "grafana" not in adr.lower() or "Not Grafana" in adr
