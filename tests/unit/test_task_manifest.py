from __future__ import annotations

from pathlib import Path

import pytest
from tests.ci.check_path_scope import TASK_ID_RE, match_path, parse_list

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
def test_found001_manifest_covers_lockfile_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-FOUND-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "uv.lock" in allowed
    assert ".env.example" in allowed
    assert ".gitignore" in allowed
    assert ".github/workflows/ci.yml" in allowed
    assert match_path(".env.example", ".env.example")
    assert match_path(".github/workflows/ci.yml", ".github/workflows/ci.yml")
    assert "apps/api/**" in allowed
    assert any(match_path("apps/api/src/itsm_api/main.py", p) for p in allowed)
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("services/execution-coordinator/main.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_found007_manifest_covers_ci_and_protects_policies() -> None:
    text = (ROOT / "tasks/ITSM-FOUND-007.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "Taskfile.yml" in allowed
    assert "README.md" in allowed
    assert ".github/workflows/**" in allowed
    assert "tests/security/**" in allowed
    assert any(match_path("docs/runbooks/reset.md", p) for p in allowed)
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/main.py", p) for p in protected)


@pytest.mark.unit
def test_con002_manifest_allows_live_read_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-CON-002.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "connectors/_sdk/**" in allowed
    assert "connectors/windows/live.py" in allowed
    assert "docs/adr/0011-authorized-lab-read-only.md" in allowed
    assert "tests/integration/test_live_read.py" in allowed
    assert "docker-compose.yml" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/vmware/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_ibm001_manifest_allows_ibmi_and_protects_other_platforms() -> None:
    text = (ROOT / "tasks/ITSM-IBM-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "connectors/ibmi/**" in allowed
    assert "connectors/_sdk/factory.py" in allowed
    assert "tests/unit/test_ibmi_adapter.py" in allowed
    assert "tests/integration/test_ibmi_connector.py" in allowed
    assert "tests/integration/test_ibmi_live.py" in allowed
    assert any(match_path("connectors/aws/adapter.py", p) for p in protected)
    assert any(match_path("connectors/vmware/adapter.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_cld001_manifest_allows_cloud_trees_and_protects_ibmi() -> None:
    text = (ROOT / "tasks/ITSM-CLD-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "connectors/aws/**" in allowed
    assert "connectors/azure/**" in allowed
    assert "connectors/gcp/**" in allowed
    assert "connectors/oci/**" in allowed
    assert "connectors/_sdk/factory.py" in allowed
    assert "tests/unit/test_aws_adapter.py" in allowed
    assert "tests/unit/test_cloud_adapters.py" in allowed
    assert "tests/integration/test_aws_connector.py" in allowed
    assert any(match_path("connectors/ibmi/adapter.py", p) for p in protected)
    assert any(match_path("connectors/vmware/adapter.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_k8s001_manifest_allows_kubernetes_and_protects_other_platforms() -> None:
    text = (ROOT / "tasks/ITSM-K8S-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "connectors/kubernetes/**" in allowed
    assert "connectors/_sdk/factory.py" in allowed
    assert "tests/unit/test_kubernetes_adapter.py" in allowed
    assert "tests/integration/test_kubernetes_connector.py" in allowed
    assert "tests/ci/check_path_scope.py" in allowed
    assert TASK_ID_RE.search("ITSM-K8S-001")
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("connectors/aws/adapter.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_lnx001_manifest_allows_linux_and_protects_other_platforms() -> None:
    text = (ROOT / "tasks/ITSM-LNX-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "connectors/linux/**" in allowed
    assert "connectors/_sdk/factory.py" in allowed
    assert "tests/unit/test_linux_adapter.py" in allowed
    assert "tests/integration/test_linux_connector.py" in allowed
    assert any(match_path("connectors/windows/adapter.py", p) for p in protected)
    assert any(match_path("connectors/kubernetes/adapter.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_win001_manifest_allows_windows_and_protects_other_platforms() -> None:
    text = (ROOT / "tasks/ITSM-WIN-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "connectors/windows/**" in allowed
    assert "connectors/_sdk/factory.py" in allowed
    assert "tests/unit/test_windows_adapter.py" in allowed
    assert "tests/integration/test_windows_connector.py" in allowed
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("connectors/kubernetes/adapter.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_con001_manifest_allows_registry_and_protects_platforms() -> None:
    text = (ROOT / "tasks/ITSM-CON-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/connectors/**" in allowed
    assert "apps/api/src/itsm_api/routers/connectors.py" in allowed
    assert "connectors/_sdk/**" in allowed
    assert "migrations/versions/0024_integration_connectors.py" in allowed
    assert "docs/adr/0010-connector-registry.md" in allowed
    assert "tests/integration/test_connectors.py" in allowed
    assert "tests/unit/test_connector_factory.py" in allowed
    assert any(match_path("connectors/windows/adapter.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_val001_manifest_allows_validation_and_protects_states() -> None:
    text = (ROOT / "tasks/ITSM-VAL-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/execution/**" in allowed
    assert "apps/api/src/itsm_api/routers/executions.py" in allowed
    assert "apps/api/src/itsm_api/modules/incidents/service.py" in allowed
    assert "migrations/versions/0023_automation_validations.py" in allowed
    assert "tests/integration/test_validation.py" in allowed
    assert "tests/unit/test_g9_fixtures.py" in allowed
    assert any(
        match_path("apps/api/src/itsm_api/modules/incidents/states.py", p) for p in protected
    )
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_exe001_manifest_allows_runner_and_protects_web() -> None:
    text = (ROOT / "tasks/ITSM-EXE-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/execution/**" in allowed
    assert "apps/api/src/itsm_api/routers/executions.py" in allowed
    assert "services/execution-coordinator/**" in allowed
    assert "connectors/_sdk/mock.py" in allowed
    assert "migrations/versions/0022_automation_executions.py" in allowed
    assert "docs/adr/0009-gated-lab-mock-execute.md" in allowed
    assert "tests/integration/test_executions.py" in allowed
    assert "tests/unit/test_health_endpoints.py" in allowed
    assert any(match_path("services/execution-coordinator/README.md", p) for p in allowed)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)


@pytest.mark.unit
def test_apr001_manifest_allows_approvals_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-APR-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/remediation/**" in allowed
    assert "apps/api/src/itsm_api/modules/approval/**" in allowed
    assert "apps/api/src/itsm_api/routers/approvals.py" in allowed
    assert "services/approvals/**" in allowed
    assert "migrations/versions/0021_approval_decisions.py" in allowed
    assert "tests/unit/test_approval_binding.py" in allowed
    assert "tests/integration/test_approvals.py" in allowed
    assert any(match_path("services/approvals/README.md", p) for p in allowed)
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_pol001_manifest_allows_policy_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-POL-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "policies/**" in allowed
    assert "apps/api/src/itsm_api/modules/policy/**" in allowed
    assert "apps/api/src/itsm_api/routers/policies.py" in allowed
    assert "migrations/versions/0020_approval_policies.py" in allowed
    assert "tests/unit/test_policy_evaluator.py" in allowed
    assert "tests/integration/test_policies.py" in allowed
    assert any(match_path("policies/lab-execution.yaml", p) for p in allowed)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("connectors/_sdk/mock.py", p) for p in protected)
    assert any(match_path("services/approvals/README.md", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_sdk001_manifest_allows_mock_sdk_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-SDK-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "connectors/_sdk/**" in allowed
    assert "tests/unit/test_connector_sdk.py" in allowed
    assert "tests/integration/test_execution_disabled.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("services/approvals/README.md", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_rem001_manifest_allows_packages_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-REM-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/remediation/**" in allowed
    assert "apps/api/src/itsm_api/modules/automation/**" in allowed
    assert "apps/api/src/itsm_api/routers/packages.py" in allowed
    assert "migrations/versions/0019_automation_packages.py" in allowed
    assert "tests/unit/test_package_digest.py" in allowed
    assert "tests/integration/test_packages.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("connectors/_sdk/mock.py", p) for p in protected)
    assert any(match_path("services/approvals/README.md", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_oi001_manifest_allows_event_adapter_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-OI-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/events/**" in allowed
    assert "migrations/versions/0032_event_ucem_adapter.py" in allowed
    assert "tests/unit/test_event_ucem_adapter.py" in allowed
    assert "tests/integration/test_event_ucem_ingest.py" in allowed
    assert "docs/adr/0045-ucem-event-adapter.md" in allowed
    assert "docs/intelligence/**" in allowed
    assert any(
        match_path("apps/api/src/itsm_api/modules/events/adapter.py", p) for p in allowed
    )
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_knw012_manifest_allows_aws_corpus_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-KNW-012.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/knowledge_corpus/**" in allowed
    assert "apps/api/src/itsm_api/devseed.py" in allowed
    assert "apps/web/**" in allowed
    assert "docs/adr/0051-aws-knowledge-corpus.md" in allowed
    assert "tests/unit/test_knowledge_corpus.py" in allowed
    assert "tests/unit/test_knowledge_ui.py" in allowed
    assert "tests/integration/test_aws_knowledge.py" in allowed
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in allowed)
    assert any(
        match_path("apps/api/src/itsm_api/knowledge_corpus/aws.py", p) for p in allowed
    )
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_knw011_manifest_allows_azure_corpus_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-KNW-011.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/knowledge_corpus/**" in allowed
    assert "apps/api/src/itsm_api/devseed.py" in allowed
    assert "apps/web/**" in allowed
    assert "docs/adr/0048-azure-knowledge-corpus.md" in allowed
    assert "tests/unit/test_knowledge_corpus.py" in allowed
    assert "tests/unit/test_knowledge_ui.py" in allowed
    assert "tests/integration/test_azure_knowledge.py" in allowed
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in allowed)
    assert any(
        match_path("apps/api/src/itsm_api/knowledge_corpus/azure.py", p) for p in allowed
    )
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_knw010_manifest_allows_application_corpus_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-KNW-010.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/knowledge_corpus/**" in allowed
    assert "apps/api/src/itsm_api/devseed.py" in allowed
    assert "apps/web/**" in allowed
    assert "docs/adr/0046-application-knowledge-corpus.md" in allowed
    assert "tests/unit/test_knowledge_corpus.py" in allowed
    assert "tests/unit/test_knowledge_ui.py" in allowed
    assert "tests/integration/test_application_knowledge.py" in allowed
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in allowed)
    assert any(
        match_path("apps/api/src/itsm_api/knowledge_corpus/application.py", p) for p in allowed
    )
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_oi002_manifest_allows_catalog_import_and_protects_knowledge_and_execute() -> None:
    text = (ROOT / "tasks/ITSM-OI-002.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/intelligence/**" in allowed
    assert "apps/api/src/itsm_api/intelligence_catalogs/**" in allowed
    assert "migrations/versions/0033_oi_catalog_definitions.py" in allowed
    assert "tests/unit/test_oi_catalog_parser.py" in allowed
    assert "tests/integration/test_oi_catalog_import.py" in allowed
    assert "docs/adr/0047-oi-catalog-import.md" in allowed
    assert "docs/intelligence/**" in allowed
    assert any(
        match_path("apps/api/src/itsm_api/modules/intelligence/import_catalog.py", p)
        for p in allowed
    )
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(
        match_path("apps/api/src/itsm_api/knowledge_corpus/application.py", p) for p in protected
    )
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_oi003_manifest_allows_identification_and_protects_knowledge_and_execute() -> None:
    text = (ROOT / "tasks/ITSM-OI-003.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/intelligence/**" in allowed
    assert "migrations/versions/0034_oi_identification_assessments.py" in allowed
    assert "tests/unit/test_oi_identification_scoring.py" in allowed
    assert "tests/integration/test_oi_identification.py" in allowed
    assert "docs/adr/0049-oi-identification-engine.md" in allowed
    assert "docs/intelligence/**" in allowed
    assert any(
        match_path("apps/api/src/itsm_api/modules/intelligence/identify.py", p)
        for p in allowed
    )
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(
        match_path("apps/api/src/itsm_api/knowledge_corpus/application.py", p) for p in protected
    )
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_oi004_manifest_allows_event_graph_and_protects_knowledge_and_execute() -> None:
    text = (ROOT / "tasks/ITSM-OI-004.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/events/**" in allowed
    assert "apps/api/src/itsm_api/routers/events.py" in allowed
    assert "apps/web/app/noc/**" in allowed
    assert "migrations/versions/0035_oi_event_graph.py" in allowed
    assert "tests/unit/test_oi_event_graph.py" in allowed
    assert "tests/integration/test_oi_event_graph_store.py" in allowed
    assert "docs/adr/0050-oi-event-graph.md" in allowed
    assert "docs/intelligence/**" in allowed
    assert any(
        match_path("apps/api/src/itsm_api/modules/events/graph.py", p) for p in allowed
    )
    assert any(match_path("apps/web/app/noc/event-graph.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(
        match_path("apps/api/src/itsm_api/knowledge_corpus/azure.py", p) for p in protected
    )
    assert any(
        match_path("apps/api/src/itsm_api/knowledge_corpus/aws.py", p) for p in protected
    )
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_oi006_manifest_allows_agents_and_protects_knowledge_and_execute() -> None:
    text = (ROOT / "tasks/ITSM-OI-006.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/intelligence/**" in allowed
    assert "apps/api/src/itsm_api/routers/intelligence.py" in allowed
    assert "apps/api/src/itsm_api/main.py" in allowed
    assert "apps/web/app/noc/**" in allowed
    assert "migrations/versions/0037_oi_scheduled_agents.py" in allowed
    assert "tests/unit/test_oi_agents.py" in allowed
    assert "tests/integration/test_oi_scheduled_agents.py" in allowed
    assert "docs/adr/0053-oi-scheduled-agents.md" in allowed
    assert "docs/intelligence/**" in allowed
    assert any(
        match_path("apps/api/src/itsm_api/modules/intelligence/scheduler.py", p)
        for p in allowed
    )
    assert any(match_path("apps/web/app/noc/agents-list.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(
        match_path("apps/api/src/itsm_api/knowledge_corpus/aws.py", p) for p in protected
    )
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)



@pytest.mark.unit
def test_prb002_manifest_allows_problem_forms_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-PRB-002.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docs/adr/0058-problem-forms.md" in allowed
    assert "tests/unit/test_problem_forms_ui.py" in allowed
    assert "tasks/ITSM-PRB-002.yaml" in allowed
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("apps/web/app/desk/changes/page.tsx", p) for p in protected)
    assert any(match_path("apps/web/app/catalog/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)


@pytest.mark.unit
def test_rpt001_manifest_allows_lab_reports_and_protects_knowledge_and_execute() -> None:
    text = (ROOT / "tasks/ITSM-RPT-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/reports/**" in allowed
    assert "apps/api/src/itsm_api/routers/reports.py" in allowed
    assert "apps/api/src/itsm_api/routers/dashboards.py" in allowed
    assert "apps/api/src/itsm_api/main.py" in allowed
    assert "apps/api/src/itsm_api/devseed.py" in allowed
    assert "apps/web/**" in allowed
    assert "migrations/versions/0039_reporting_lab_aggregates.py" in allowed
    assert "tests/unit/test_reports.py" in allowed
    assert "tests/integration/test_lab_reports.py" in allowed
    assert "docs/adr/0056-lab-reports.md" in allowed
    assert "domains/reporting/**" in allowed
    assert any(match_path("apps/api/src/itsm_api/modules/reports/service.py", p) for p in allowed)
    assert any(match_path("apps/web/app/reports/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/knowledge_corpus/aws.py", p) for p in protected)
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("infrastructure/helm/Chart.yaml", p) for p in protected)
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)


@pytest.mark.unit
def test_oi008_manifest_allows_hardening_and_protects_knowledge_and_execute() -> None:
    text = (ROOT / "tasks/ITSM-OI-008.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/intelligence/**" in allowed
    assert "apps/api/src/itsm_api/routers/intelligence.py" in allowed
    assert "apps/api/src/itsm_api/routers/events.py" in allowed
    assert "tests/unit/test_oi_hardening.py" in allowed
    assert "tests/integration/test_oi_hardening_gate.py" in allowed
    assert "docs/adr/0055-oi-hardening-lab-rollout.md" in allowed
    assert "docs/runbooks/operational-intelligence.md" in allowed
    assert "docs/intelligence/**" in allowed
    assert ".env.example" in allowed
    assert any(
        match_path("apps/api/src/itsm_api/modules/intelligence/flags.py", p)
        for p in allowed
    )
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(
        match_path("apps/api/src/itsm_api/knowledge_corpus/aws.py", p) for p in protected
    )
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_oi007_manifest_allows_remediation_bind_and_protects_knowledge_and_execute() -> None:
    text = (ROOT / "tasks/ITSM-OI-007.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/intelligence/**" in allowed
    assert "apps/api/src/itsm_api/routers/intelligence.py" in allowed
    assert "apps/api/src/itsm_api/main.py" in allowed
    assert "apps/web/app/noc/**" in allowed
    assert "apps/web/app/desk/**" in allowed
    assert "migrations/versions/0038_oi_remediation_binding.py" in allowed
    assert "tests/unit/test_oi_remediation.py" in allowed
    assert "tests/integration/test_oi_remediation_binding.py" in allowed
    assert "docs/adr/0054-oi-remediation-binding.md" in allowed
    assert "docs/intelligence/**" in allowed
    assert any(
        match_path("apps/api/src/itsm_api/modules/intelligence/remediation.py", p)
        for p in allowed
    )
    assert any(match_path("apps/web/app/noc/remediations-list.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(
        match_path("apps/api/src/itsm_api/knowledge_corpus/aws.py", p) for p in protected
    )
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_oi005_manifest_allows_rca_impact_and_protects_knowledge_and_execute() -> None:
    text = (ROOT / "tasks/ITSM-OI-005.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/events/**" in allowed
    assert "apps/api/src/itsm_api/modules/intelligence/**" in allowed
    assert "apps/api/src/itsm_api/routers/events.py" in allowed
    assert "apps/web/app/noc/**" in allowed
    assert "migrations/versions/0036_oi_rca_impact.py" in allowed
    assert "tests/unit/test_oi_rca.py" in allowed
    assert "tests/integration/test_oi_rca_impact.py" in allowed
    assert "docs/adr/0052-oi-rca-impact.md" in allowed
    assert "docs/intelligence/**" in allowed
    assert any(
        match_path("apps/api/src/itsm_api/modules/intelligence/rca.py", p) for p in allowed
    )
    assert any(match_path("apps/web/app/noc/rca-list.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(
        match_path("apps/api/src/itsm_api/knowledge_corpus/aws.py", p) for p in protected
    )
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_knw009_manifest_allows_middleware_corpus_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-KNW-009.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/knowledge_corpus/**" in allowed
    assert "apps/api/src/itsm_api/devseed.py" in allowed
    assert "apps/web/**" in allowed
    assert "docs/adr/0044-middleware-knowledge-corpus.md" in allowed
    assert "tests/unit/test_knowledge_corpus.py" in allowed
    assert "tests/unit/test_knowledge_ui.py" in allowed
    assert "tests/integration/test_middleware_knowledge.py" in allowed
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in allowed)
    assert any(
        match_path("apps/api/src/itsm_api/knowledge_corpus/middleware.py", p) for p in allowed
    )
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_knw008_manifest_allows_iseries_corpus_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-KNW-008.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/knowledge_corpus/**" in allowed
    assert "apps/api/src/itsm_api/devseed.py" in allowed
    assert "apps/web/**" in allowed
    assert "docs/adr/0043-iseries-knowledge-corpus.md" in allowed
    assert "tests/unit/test_knowledge_corpus.py" in allowed
    assert "tests/unit/test_knowledge_ui.py" in allowed
    assert "tests/integration/test_iseries_knowledge.py" in allowed
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/knowledge_corpus/iseries.py", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_knw007_manifest_allows_database_corpus_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-KNW-007.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/knowledge_corpus/**" in allowed
    assert "apps/api/src/itsm_api/devseed.py" in allowed
    assert "apps/web/**" in allowed
    assert "docs/adr/0042-database-knowledge-corpus.md" in allowed
    assert "tests/unit/test_knowledge_corpus.py" in allowed
    assert "tests/unit/test_knowledge_ui.py" in allowed
    assert "tests/integration/test_database_knowledge.py" in allowed
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/knowledge_corpus/database.py", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_knw006_manifest_allows_network_corpus_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-KNW-006.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/knowledge_corpus/**" in allowed
    assert "apps/api/src/itsm_api/devseed.py" in allowed
    assert "apps/web/**" in allowed
    assert "docs/adr/0041-network-knowledge-corpus.md" in allowed
    assert "tests/unit/test_knowledge_corpus.py" in allowed
    assert "tests/unit/test_knowledge_ui.py" in allowed
    assert "tests/integration/test_network_knowledge.py" in allowed
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/knowledge_corpus/network.py", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_knw005_manifest_allows_kubernetes_corpus_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-KNW-005.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/knowledge_corpus/**" in allowed
    assert "apps/api/src/itsm_api/devseed.py" in allowed
    assert "apps/web/**" in allowed
    assert "docs/adr/0040-kubernetes-knowledge-corpus.md" in allowed
    assert "tests/unit/test_knowledge_corpus.py" in allowed
    assert "tests/unit/test_knowledge_ui.py" in allowed
    assert "tests/integration/test_kubernetes_knowledge.py" in allowed
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in allowed)
    assert any(
        match_path("apps/api/src/itsm_api/knowledge_corpus/kubernetes.py", p) for p in allowed
    )
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/kubernetes/adapter.py", p) for p in protected)
    assert any(match_path("infrastructure/kubernetes/chart.yaml", p) for p in protected)


@pytest.mark.unit
def test_knw004_manifest_allows_linux_corpus_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-KNW-004.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/knowledge_corpus/**" in allowed
    assert "apps/api/src/itsm_api/devseed.py" in allowed
    assert "apps/web/**" in allowed
    assert "docs/adr/0039-linux-knowledge-corpus.md" in allowed
    assert "tests/unit/test_knowledge_corpus.py" in allowed
    assert "tests/unit/test_knowledge_ui.py" in allowed
    assert "tests/integration/test_linux_knowledge.py" in allowed
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/knowledge_corpus/linux.py", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_knw003_manifest_allows_corpus_web_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-KNW-003.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/knowledge_corpus/**" in allowed
    assert "apps/api/src/itsm_api/devseed.py" in allowed
    assert "apps/web/**" in allowed
    assert "docs/adr/0038-windows-knowledge-corpus.md" in allowed
    assert "tests/unit/test_knowledge_corpus.py" in allowed
    assert "tests/unit/test_knowledge_ui.py" in allowed
    assert "tests/integration/test_windows_knowledge.py" in allowed
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/knowledge_corpus/windows.py", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/windows/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_knw002_manifest_allows_drafts_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-KNW-002.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/knowledge/**" in allowed
    assert "apps/api/src/itsm_api/modules/knowledge/**" in allowed
    assert "apps/api/src/itsm_api/routers/knowledge.py" in allowed
    assert "apps/api/src/itsm_api/modules/incidents/service.py" in allowed
    assert "migrations/versions/0018_knowledge_drafts_review.py" in allowed
    assert "tests/integration/test_knowledge_drafts.py" in allowed
    assert "tests/integration/test_investigations.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    states = "apps/api/src/itsm_api/modules/incidents/states.py"
    assert any(match_path(states, p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_inv001_manifest_allows_investigations_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-INV-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/ai/**" in allowed
    assert "apps/api/src/itsm_api/routers/incidents.py" in allowed
    assert "apps/api/src/itsm_api/modules/incidents/service.py" in allowed
    assert "migrations/versions/0017_investigations.py" in allowed
    assert "tests/integration/test_investigations.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    states = "apps/api/src/itsm_api/modules/incidents/states.py"
    assert any(match_path(states, p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("services/ai-gateway/README.md", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_knw001_manifest_allows_knowledge_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-KNW-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/knowledge/**" in allowed
    assert "apps/api/src/itsm_api/modules/knowledge/**" in allowed
    assert "apps/api/src/itsm_api/routers/knowledge.py" in allowed
    assert "migrations/versions/0016_knowledge_retrieval.py" in allowed
    assert "tests/integration/test_knowledge.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("services/ai-gateway/README.md", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_ai001_manifest_allows_gateway_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-AI-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/ai/**" in allowed
    assert "apps/api/src/itsm_api/routers/ai.py" in allowed
    assert "migrations/versions/0015_ai_gateway.py" in allowed
    assert "services/ai-gateway/README.md" in allowed
    assert "tests/integration/test_ai_gateway.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_evt004_manifest_allows_enrichment_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-EVT-004.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/events/**" in allowed
    assert "apps/api/src/itsm_api/modules/events/**" in allowed
    assert "apps/api/src/itsm_api/modules/incidents/service.py" in allowed
    assert "migrations/versions/0014_incident_event_enrichment.py" in allowed
    assert "tests/integration/test_event_enrichment.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    states = "apps/api/src/itsm_api/modules/incidents/states.py"
    assert any(match_path(states, p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("connectors/monitoring/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_evt003_manifest_allows_events_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-EVT-003.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/events/**" in allowed
    assert "apps/api/src/itsm_api/modules/events/**" in allowed
    assert "apps/api/src/itsm_api/routers/events.py" in allowed
    assert "migrations/versions/0013_event_correlation.py" in allowed
    assert "tests/unit/test_event_correlation_types.py" in allowed
    assert "tests/integration/test_event_correlation.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("connectors/monitoring/adapter.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_evt002_manifest_allows_events_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-EVT-002.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/events/**" in allowed
    assert "apps/api/src/itsm_api/modules/events/**" in allowed
    assert "migrations/versions/0012_event_dedup.py" in allowed
    assert "tests/integration/test_event_dedup.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("connectors/monitoring/adapter.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_evt001_manifest_allows_events_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-EVT-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/events/**" in allowed
    assert "apps/api/src/itsm_api/modules/events/**" in allowed
    assert "apps/api/src/itsm_api/routers/events.py" in allowed
    assert "migrations/versions/0011_event_ingestion.py" in allowed
    assert "tests/integration/test_tenant_isolation.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("connectors/monitoring/adapter.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_sla001_manifest_allows_sla_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-SLA-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/sla/**" in allowed
    assert "apps/api/src/itsm_api/modules/sla/**" in allowed
    assert "apps/api/src/itsm_api/modules/incidents/service.py" in allowed
    assert "migrations/versions/0010_sla_policies.py" in allowed
    assert "tests/integration/test_tenant_isolation.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("connectors/monitoring/adapter.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_cmdb001_manifest_allows_cmdb_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-CMDB-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/cmdb/**" in allowed
    assert "apps/api/src/itsm_api/modules/cmdb/**" in allowed
    assert "migrations/versions/0009_cmdb_items.py" in allowed
    assert "tests/unit/test_cmdb_types.py" in allowed
    assert "tests/integration/test_tenant_isolation.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("connectors/monitoring/adapter.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_cmdb003_manifest_allows_estate_and_protects_contract() -> None:
    text = (ROOT / "tasks/ITSM-CMDB-003.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/cmdb/estate.py" in allowed
    assert "apps/api/src/itsm_api/devseed.py" in allowed
    assert "migrations/versions/0040_cmdb_device_classes.py" in allowed
    assert "docs/adr/0060-cmdb-device-estate.md" in allowed
    assert "apps/web/lib/cmdb.ts" in allowed
    assert "apps/web/app/cmdb/page.tsx" in allowed
    assert "tests/integration/test_cmdb_device_estate.py" in allowed
    assert any(match_path("apps/web/app/cmdb/[id]/page.tsx", p) for p in allowed)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("docker-compose.yml", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)
    assert any(match_path("apps/web/app/desk/changes/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_cmdb002_manifest_allows_web_forms_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-CMDB-002.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docs/adr/0059-cmdb-forms.md" in allowed
    assert "tests/unit/test_cmdb_ui.py" in allowed
    assert "tests/integration/test_restore_drill.py" in allowed
    assert "domains/cmdb/README.md" in allowed
    assert any(match_path("apps/web/app/cmdb/page.tsx", p) for p in allowed)
    assert any(match_path("apps/web/app/cmdb/new/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)
    assert any(match_path("apps/web/app/desk/changes/page.tsx", p) for p in protected)
    assert any(match_path("apps/web/app/knowledge/page.tsx", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_req001_manifest_allows_requests_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-REQ-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/requests/**" in allowed
    assert "domains/catalog/**" in allowed
    assert "apps/api/src/itsm_api/modules/requests/**" in allowed
    assert "tests/integration/test_tenant_isolation.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("services/approvals/main.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_chg002_manifest_allows_change_forms_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-CHG-002.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/app/desk/changes/**" in allowed
    assert "docs/adr/0057-change-forms.md" in allowed
    assert "tests/unit/test_change_ui.py" in allowed
    assert any(match_path("apps/web/app/desk/changes/page.tsx", p) for p in allowed)
    assert any(match_path("apps/web/app/desk/changes/new/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)
    assert any(match_path("apps/web/app/cmdb/page.tsx", p) for p in protected)
    assert any(match_path("apps/web/lib/catalog-form.ts", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_chg001_manifest_allows_changes_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-CHG-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/changes/**" in allowed
    assert "apps/api/src/itsm_api/modules/changes/**" in allowed
    assert "tests/integration/test_tenant_isolation.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("services/approvals/main.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_prb001_manifest_allows_problems_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-PRB-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/problems/**" in allowed
    assert "apps/api/src/itsm_api/modules/problems/**" in allowed
    assert "tests/integration/test_tenant_isolation.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("services/approvals/main.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_maj001_manifest_allows_overlay_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-MAJ-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/incidents/**" in allowed
    assert "apps/api/src/itsm_api/modules/incidents/**" in allowed
    assert "apps/api/src/itsm_api/routers/incidents.py" in allowed
    assert "migrations/versions/0025_incident_major.py" in allowed
    assert "docs/adr/0012-major-incident.md" in allowed
    assert "tests/integration/test_major_incident.py" in allowed
    assert "packages/api-contracts/openapi.yaml" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("domains/assets/README.md", p) for p in protected)


@pytest.mark.unit
def test_ast001_manifest_allows_assets_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-AST-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/assets/**" in allowed
    assert "apps/api/src/itsm_api/modules/assets/**" in allowed
    assert "apps/api/src/itsm_api/routers/assets.py" in allowed
    assert "migrations/versions/0026_cmdb_assets.py" in allowed
    assert "docs/adr/0013-assets-vs-configuration-items.md" in allowed
    assert "tests/integration/test_assets.py" in allowed
    assert "apps/api/src/itsm_api/devseed.py" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("domains/releases/README.md", p) for p in protected)


@pytest.mark.unit
def test_rel001_manifest_allows_releases_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-REL-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/releases/**" in allowed
    assert "apps/api/src/itsm_api/modules/releases/**" in allowed
    assert "apps/api/src/itsm_api/routers/releases.py" in allowed
    assert "migrations/versions/0027_change_releases.py" in allowed
    assert "docs/adr/0014-release-deployment-records.md" in allowed
    assert "tests/integration/test_releases.py" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("domains/forms/README.md", p) for p in protected)


@pytest.mark.unit
def test_frm001_manifest_allows_forms_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-FRM-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/forms/**" in allowed
    assert "apps/api/src/itsm_api/modules/forms/**" in allowed
    assert "apps/api/src/itsm_api/routers/forms.py" in allowed
    assert "apps/api/src/itsm_api/modules/requests/service.py" in allowed
    assert "apps/api/src/itsm_api/routers/requests.py" in allowed
    assert "migrations/versions/0028_catalog_form_revisions.py" in allowed
    assert "docs/adr/0015-versioned-forms.md" in allowed
    assert "tests/integration/test_forms.py" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("domains/dashboards/README.md", p) for p in protected)
    assert any(match_path("domains/improvement/README.md", p) for p in protected)


@pytest.mark.unit
def test_dsh001_manifest_allows_dashboards_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-DSH-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/dashboards/**" in allowed
    assert "apps/api/src/itsm_api/modules/dashboards/**" in allowed
    assert "apps/api/src/itsm_api/routers/dashboards.py" in allowed
    assert "migrations/versions/0029_reporting_dashboards.py" in allowed
    assert "docs/adr/0016-tenant-reporting-api.md" in allowed
    assert "tests/integration/test_dashboards.py" in allowed
    assert "tests/integration/test_tenant_isolation.py" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("domains/improvement/README.md", p) for p in protected)


@pytest.mark.unit
def test_adm001_manifest_allows_web_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-ADM-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docs/adr/0030-admin-ui.md" in allowed
    assert "tests/unit/test_admin_ui.py" in allowed
    assert any(match_path("apps/web/app/admin/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_cat001_manifest_allows_web_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-CAT-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docs/adr/0029-catalog-ui.md" in allowed
    assert "tests/unit/test_catalog_ui.py" in allowed
    assert any(match_path("apps/web/app/catalog/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_ui008_manifest_allows_web_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-UI-008.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docs/adr/0037-noc-architecture-chrome.md" in allowed
    assert any(match_path("apps/web/app/noc/architecture-map.tsx", p) for p in allowed)
    assert any(match_path("apps/web/lib/architecture-chrome.ts", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)


@pytest.mark.unit
def test_ui007_manifest_allows_web_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-UI-007.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docs/adr/0036-noc-architecture-map.md" in allowed
    assert any(match_path("apps/web/app/noc/architecture-map.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)


@pytest.mark.unit
def test_ui006_manifest_allows_web_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-UI-006.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/app/noc/page.tsx" in allowed
    assert "docs/adr/0035-noc-event-link-underline.md" in allowed
    assert "tests/unit/test_noc_ui.py" in allowed
    assert any(match_path("apps/web/app/noc/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)


@pytest.mark.unit
def test_ui005_manifest_allows_web_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-UI-005.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docs/adr/0034-noc-event-id-links.md" in allowed
    assert "tests/unit/test_noc_ui.py" in allowed
    assert any(match_path("apps/web/app/noc/page.tsx", p) for p in allowed)
    assert any(match_path("apps/web/lib/event-href.ts", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_ui004_manifest_allows_web_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-UI-004.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docs/adr/0033-noc-severity-rows.md" in allowed
    assert "tests/unit/test_noc_ui.py" in allowed
    assert any(match_path("apps/web/app/noc/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_ui003_manifest_allows_web_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-UI-003.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docs/adr/0032-distinctive-chrome.md" in allowed
    assert "tests/unit/test_ui_shell.py" in allowed
    assert any(match_path("apps/web/components/app-sidebar.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_ui002_manifest_allows_web_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-UI-002.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docs/adr/0031-shell-color.md" in allowed
    assert "tests/unit/test_ui_shell.py" in allowed
    assert any(match_path("apps/web/components/app-shell.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_ui001_manifest_allows_web_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-UI-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docs/adr/0028-app-shell.md" in allowed
    assert "tests/unit/test_ui_shell.py" in allowed
    assert "NOTICE" in allowed
    assert any(match_path("apps/web/components/app-shell.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_noc001_manifest_allows_web_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-NOC-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docs/adr/0027-noc-ui.md" in allowed
    assert "tests/unit/test_noc_ui.py" in allowed
    assert any(match_path("apps/web/app/noc/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_dsk001_manifest_allows_web_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-DSK-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docs/adr/0026-product-ui.md" in allowed
    assert "tests/unit/test_desk_ui.py" in allowed
    assert any(match_path("apps/web/app/desk/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)


@pytest.mark.unit
def test_ops001_manifest_allows_ops_docs_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-OPS-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "docs/runbooks/operations.md" in allowed
    assert "docs/traceability.md" in allowed
    assert "docs/adr/0025-phase9-exit.md" in allowed
    assert "tests/integration/test_phase9_exit.py" in allowed
    assert "packages/api-contracts/openapi.yaml" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path(".github/workflows/ci.yml", p) for p in protected)


@pytest.mark.unit
def test_pkg001_manifest_allows_changelog_ci_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-PKG-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "CHANGELOG.md" in allowed
    assert "Taskfile.yml" in allowed
    assert ".github/workflows/ci.yml" in allowed
    assert "NOTICE" in allowed
    assert "tests/unit/test_lab_package.py" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("infrastructure/helm/Chart.yaml", p) for p in protected)


@pytest.mark.unit
def test_seed001_manifest_allows_devseed_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-SEED-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/devseed.py" in allowed
    assert "apps/api/src/itsm_api/lab.py" in allowed
    assert "tests/unit/test_devseed.py" in allowed
    assert "tests/integration/test_demo_seed.py" in allowed
    assert "tests/integration/test_dashboards.py" in allowed
    assert any(match_path("apps/api/src/itsm_api/devseed.py", p) for p in allowed)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_fix002_manifest_allows_realm_seed_and_protects_ui() -> None:
    text = (ROOT / "tasks/ITSM-FIX-002.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "infrastructure/docker/keycloak/realm-itsm.json" in allowed
    assert "tests/unit/test_keycloak_realm.py" in allowed
    assert any(
        match_path("infrastructure/docker/keycloak/realm-itsm.json", p) for p in allowed
    )
    assert any(match_path("apps/web/lib/roles.ts", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_fix001_manifest_allows_conftest_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-FIX-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "tests/conftest.py" in allowed
    assert "tests/integration/test_lab_db_reset.py" in allowed
    assert "tests/integration/test_phase9_pilot.py" in allowed
    assert "docker-compose.yml" in allowed
    assert "docs/adr/0003-lab-compose-profiles.md" in allowed
    assert "docs/runbooks/setup.md" in allowed
    assert "docs/pilot-gap-catalog.md" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path(".github/workflows/ci.yml", p) for p in protected)


@pytest.mark.unit
def test_fbk001_manifest_allows_templates_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-FBK-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert ".github/ISSUE_TEMPLATE/**" in allowed
    assert "SECURITY.md" in allowed
    assert "docs/runbooks/pilot.md" in allowed
    assert "tests/unit/test_feedback_intake.py" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path(".github/workflows/ci.yml", p) for p in protected)


@pytest.mark.unit
def test_plt001_manifest_allows_pilot_docs_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-PLT-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "docs/runbooks/pilot.md" in allowed
    assert "docs/pilot-gap-catalog.md" in allowed
    assert "docs/adr/0024-lab-pilot.md" in allowed
    assert "tests/integration/test_phase9_pilot.py" in allowed
    assert "packages/api-contracts/openapi.yaml" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path(".github/workflows/ci.yml", p) for p in protected)


@pytest.mark.unit
def test_aie001_manifest_allows_evals_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-AIE-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "tests/evals/**" in allowed
    assert "docs/adr/0023-ai-eval-and-phase8-exit.md" in allowed
    assert "tests/integration/test_phase8_exit.py" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_a11y001_manifest_allows_web_shell_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-A11Y-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docs/adr/0022-accessibility-shell.md" in allowed
    assert ".github/workflows/ci.yml" in allowed
    assert "pnpm-lock.yaml" in allowed
    assert ".github/sbom/itsm-master.cdx.json" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in allowed)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)


@pytest.mark.unit
def test_perf001_manifest_allows_load_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-PERF-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/metrics.py" in allowed
    assert "tests/performance/**" in allowed
    assert "docs/adr/0021-lab-load-metrics.md" in allowed
    assert "packages/api-contracts/openapi.yaml" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_rst001_manifest_allows_restore_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-RST-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert ".github/workflows/ci.yml" in allowed
    assert "docs/adr/0020-lab-restore-drill.md" in allowed
    assert "tests/ci/restore_drill.py" in allowed
    assert "tests/integration/test_restore_drill.py" in allowed
    assert "tests/unit/test_restore_runbook.py" in allowed
    assert "docs/runbooks/backup-restore.md" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_sec001_manifest_allows_security_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-SEC-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/security/**" in allowed
    assert "apps/api/src/itsm_api/routers/events.py" in allowed
    assert "migrations/versions/0031_webhook_nonces.py" in allowed
    assert "docs/adr/0019-security-hardening.md" in allowed
    assert "tests/security/generate_sbom.py" in allowed
    assert ".github/sbom/itsm-master.cdx.json" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_iso001_manifest_allows_catalog_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-ISO-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/tenancy.py" in allowed
    assert "docs/adr/0018-tenant-isolation-catalog.md" in allowed
    assert "tests/integration/test_rls_catalog.py" in allowed
    assert "tests/unit/test_isolation_inventory.py" in allowed
    assert "packages/api-contracts/openapi.yaml" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)


@pytest.mark.unit
def test_imp001_manifest_allows_improvement_and_protects_execute() -> None:
    text = (ROOT / "tasks/ITSM-IMP-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/improvement/**" in allowed
    assert "apps/api/src/itsm_api/modules/improvement/**" in allowed
    assert "apps/api/src/itsm_api/routers/improvements.py" in allowed
    assert "migrations/versions/0030_reporting_improvements.py" in allowed
    assert "docs/adr/0017-improvement-register.md" in allowed
    assert "tests/integration/test_improvements.py" in allowed
    assert "tests/integration/test_phase7_exit.py" in allowed
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)


@pytest.mark.unit
def test_inc001_manifest_allows_incidents_and_protects_execution() -> None:
    text = (ROOT / "tasks/ITSM-INC-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "domains/incidents/**" in allowed
    assert "apps/api/src/itsm_api/modules/incidents/**" in allowed
    assert "tests/integration/test_tenant_isolation.py" in allowed
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("services/approvals/main.py", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
    assert any(match_path("apps/web/app/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_ui016_manifest_allows_action_icons_and_protects_contract() -> None:
    text = (ROOT / "tasks/ITSM-UI-016.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/components/selection-actions.tsx" in allowed
    assert "apps/web/components/ui/button.tsx" in allowed
    assert "docs/adr/0070-selection-icon-actions.md" in allowed
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("docker-compose.yml", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_ui014_manifest_allows_resolve_and_protects_contract() -> None:
    text = (ROOT / "tasks/ITSM-UI-014.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/app/desk/queue-table.tsx" in allowed
    assert "apps/web/app/desk/actions.ts" in allowed
    assert "apps/web/lib/transitions.ts" in allowed
    assert "apps/api/src/itsm_api/modules/incidents/states.py" in allowed
    assert "docs/adr/0068-incident-resolve-before-close.md" in allowed
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("docker-compose.yml", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)
    assert any(match_path("apps/web/app/desk/changes/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_ui018_manifest_allows_noc_copy_removal_and_protects_contract() -> None:
    text = (ROOT / "tasks/ITSM-UI-018.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/app/noc/page.tsx" in allowed
    assert "apps/web/components/page-header.tsx" in allowed
    assert "tests/unit/test_noc_ui.py" in allowed
    assert "docs/adr/0072-noc-page-copy.md" in allowed
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("docker-compose.yml", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_ui017_manifest_allows_noc_view_icons_and_protects_contract() -> None:
    text = (ROOT / "tasks/ITSM-UI-017.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/app/noc/page.tsx" in allowed
    assert "apps/web/app/noc/view-nav.tsx" in allowed
    assert "docs/adr/0071-noc-view-icons.md" in allowed
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("docker-compose.yml", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_ui015_manifest_allows_svg_titles_and_protects_contract() -> None:
    text = (ROOT / "tasks/ITSM-UI-015.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/app/noc/architecture-map.tsx" in allowed
    assert "apps/web/app/noc/event-graph.tsx" in allowed
    assert "docs/adr/0069-svg-node-title.md" in allowed
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("docker-compose.yml", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)


@pytest.mark.unit
def test_ui013_manifest_allows_selection_actions_and_protects_contract() -> None:
    text = (ROOT / "tasks/ITSM-UI-013.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/app/noc/event-stream.tsx" in allowed
    assert "apps/web/app/desk/queue-table.tsx" in allowed
    assert "apps/api/src/itsm_api/modules/events/operator.py" in allowed
    assert "docs/adr/0067-selection-actions.md" in allowed
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("docker-compose.yml", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)
    assert any(match_path("apps/web/app/desk/changes/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_ui012_manifest_allows_event_host_and_protects_contract() -> None:
    text = (ROOT / "tasks/ITSM-UI-012.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/lib/event-href.ts" in allowed
    assert "apps/web/lib/event-host.ts" in allowed
    assert "apps/web/app/noc/page.tsx" in allowed
    assert "docs/adr/0066-event-host-column.md" in allowed
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("docker-compose.yml", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_ui011_manifest_allows_critical_text_and_protects_contract() -> None:
    text = (ROOT / "tasks/ITSM-UI-011.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/app/globals.css" in allowed
    assert "docs/adr/0065-critical-event-text.md" in allowed
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("docker-compose.yml", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_knw013_manifest_allows_confidence_and_protects_contract() -> None:
    text = (ROOT / "tasks/ITSM-KNW-013.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/lib/knowledge-confidence.ts" in allowed
    assert "apps/web/components/knowledge-confidence-list.tsx" in allowed
    assert "apps/web/app/desk/[id]/page.tsx" in allowed
    assert "apps/web/app/noc/page.tsx" in allowed
    assert "docs/adr/0064-knowledge-confidence.md" in allowed
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("docker-compose.yml", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)
    assert any(match_path("apps/web/app/desk/changes/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_ui010_manifest_allows_severity_washes_and_protects_contract() -> None:
    text = (ROOT / "tasks/ITSM-UI-010.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/app/globals.css" in allowed
    assert "docs/adr/0063-stronger-event-severity-washes.md" in allowed
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("docker-compose.yml", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_ui009_manifest_allows_column_sort_and_protects_contract() -> None:
    text = (ROOT / "tasks/ITSM-UI-009.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/lib/table-sort.ts" in allowed
    assert "apps/web/components/sort-header.tsx" in allowed
    assert "apps/web/app/cmdb/page.tsx" in allowed
    assert "apps/web/app/noc/page.tsx" in allowed
    assert "docs/adr/0062-sortable-list-columns.md" in allowed
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("docker-compose.yml", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)
    assert any(match_path("apps/web/app/desk/changes/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_oi009_manifest_allows_event_test_and_protects_contract() -> None:
    text = (ROOT / "tasks/ITSM-OI-009.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/api/src/itsm_api/modules/events/estate_signals.py" in allowed
    assert "apps/web/app/noc/event-test-form.tsx" in allowed
    assert "apps/web/lib/event-test.ts" in allowed
    assert "docs/adr/0061-estate-technology-events.md" in allowed
    assert "tests/integration/test_estate_technology_events.py" in allowed
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("docker-compose.yml", p) for p in protected)
    assert any(match_path("apps/api/src/itsm_api/routers/executions.py", p) for p in protected)
    assert any(match_path("apps/web/app/desk/problems/page.tsx", p) for p in protected)
    assert any(match_path("apps/web/app/desk/changes/page.tsx", p) for p in protected)


@pytest.mark.unit
def test_web001_manifest_moves_lab_web_off_port_3000() -> None:
    text = (ROOT / "tasks/ITSM-WEB-001.yaml").read_text(encoding="utf-8")
    allowed = parse_list(text, "allowed_paths")
    protected = parse_list(text, "protected_paths")
    assert "apps/web/**" in allowed
    assert "docker-compose.yml" in allowed
    assert "infrastructure/docker/keycloak/realm-itsm.json" in allowed
    assert "docs/runbooks/setup.md" in allowed
    assert ".env.example" in allowed
    assert any(match_path("apps/web/package.json", p) for p in allowed)
    assert any(match_path("policies/execution-deny.rego", p) for p in protected)
    assert any(match_path("packages/api-contracts/openapi.yaml", p) for p in protected)
    assert any(match_path("connectors/linux/adapter.py", p) for p in protected)
