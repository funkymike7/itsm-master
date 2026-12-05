"""OI Phase 8 hardening helpers. No GPU soak. No live Execute."""

from __future__ import annotations

from pathlib import Path

import pytest

from itsm_api.errors import load_openapi
from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.modules.intelligence.common import IntelligenceValidationError
from itsm_api.modules.intelligence.flags import OI_ENABLED_ENV, oi_enabled, require_oi_enabled
from itsm_api.modules.intelligence.hardening import (
    MAX_OUTBOX_ATTEMPTS,
    assert_no_oi_feedback_loop,
    oi_cache_key,
    redact_event_text,
    should_retry_outbox,
)
from itsm_api.modules.intelligence.identify import _event_blob
from itsm_api.modules.intelligence.permissions import (
    ACTION_ROLES,
    has_oi_permission,
    require_oi_permission,
)
from itsm_api.routers.events import _include_tokens

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
def test_flag_defaults_on_and_zero_disables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(OI_ENABLED_ENV, raising=False)
    assert oi_enabled() is True
    monkeypatch.setenv(OI_ENABLED_ENV, "")
    assert oi_enabled() is True
    monkeypatch.setenv(OI_ENABLED_ENV, "1")
    assert oi_enabled() is True
    monkeypatch.setenv(OI_ENABLED_ENV, "0")
    assert oi_enabled() is False
    with pytest.raises(IntelligenceValidationError) as cap:
        require_oi_enabled()
    assert cap.value.code == "oi_disabled"
    monkeypatch.setenv(OI_ENABLED_ENV, "off")
    assert oi_enabled() is False


@pytest.mark.unit
def test_permission_matrix_spec_14_roles() -> None:
    assert has_oi_permission(("engineer",), "read")
    assert has_oi_permission(("engineer",), "write")
    assert has_oi_permission(("engineer",), "export")
    assert not has_oi_permission(("engineer",), "execute")
    assert not has_oi_permission(("integration_writer",), "read")
    assert not has_oi_permission(("integration_writer",), "export")
    assert has_oi_permission(("auditor",), "read")
    assert has_oi_permission(("auditor",), "export")
    assert not has_oi_permission(("auditor",), "write")
    assert has_oi_permission(("remediation_approver",), "execute")
    assert has_oi_permission(("tenant_admin",), "approve")
    assert not has_oi_permission(("noc_operator",), "execute")
    with pytest.raises(IntelligenceValidationError) as cap:
        require_oi_permission(("integration_writer",), "read")
    assert cap.value.code == "oi_forbidden"
    assert set(ACTION_ROLES) == {"read", "write", "approve", "execute", "export"}


@pytest.mark.unit
def test_cache_keys_are_tenant_prefixed() -> None:
    alpha = oi_cache_key(TENANT_ALPHA_ID, "search", "53300")
    beta = oi_cache_key(TENANT_BETA_ID, "search", "53300")
    assert alpha.startswith(f"tenant:{TENANT_ALPHA_ID}:oi:search:")
    assert beta.startswith(f"tenant:{TENANT_BETA_ID}:oi:search:")
    assert alpha != beta
    with pytest.raises(ValueError, match="never the body"):
        oi_cache_key(None, "search", "53300")


@pytest.mark.unit
def test_redaction_strips_password_from_event_blob() -> None:
    blob = _event_blob(
        {
            "summary": "login failed",
            "raw": {"original_message": "password=hunter2-lab boom"},
            "extensions": {},
        }
    )
    assert "hunter2-lab" not in blob
    assert "[REDACTED]" in blob
    redacted = redact_event_text("api_key=sk-abcdefghijklmnopqrstuv")
    assert "sk-abcdefghijklmnopqrstuv" not in str(redacted)


@pytest.mark.unit
def test_outbox_retry_and_loop_prevention() -> None:
    assert should_retry_outbox(attempt=1, published=False) is True
    assert should_retry_outbox(attempt=MAX_OUTBOX_ATTEMPTS, published=False) is True
    assert should_retry_outbox(attempt=MAX_OUTBOX_ATTEMPTS + 1, published=False) is False
    assert should_retry_outbox(attempt=1, published=True) is False
    assert_no_oi_feedback_loop(None, "event.intelligence_completed")
    with pytest.raises(IntelligenceValidationError) as cap:
        assert_no_oi_feedback_loop(
            "event.intelligence_completed", "intelligence.assessment.created"
        )
    assert cap.value.code == "feedback_loop"


@pytest.mark.unit
def test_include_tokens_accept_intelligence() -> None:
    assert _include_tokens("intelligence") == {"intelligence"}
    assert _include_tokens("assessments,graph") == {"intelligence", "graph"}


@pytest.mark.unit
def test_openapi_stays_phase9_without_hardening_routes() -> None:
    spec = load_openapi()
    assert spec["info"]["version"] == "0.9.0-phase9"
    paths = spec.get("paths") or {}
    yaml_text = (ROOT / "packages/api-contracts/openapi.yaml").read_text(encoding="utf-8")
    assert "0.9.0-phase9" in yaml_text
    assert not any("/intelligence/export" in path for path in paths)
    assert not any("/intelligence/definitions" in path for path in paths)
    assert "ITSM_OI_ENABLED" not in yaml_text


@pytest.mark.unit
def test_runbook_and_adr_cover_rollback_without_gpu_soak() -> None:
    runbook = (ROOT / "docs/runbooks/operational-intelligence.md").read_text(encoding="utf-8")
    adr = (ROOT / "docs/adr/0055-oi-hardening-lab-rollout.md").read_text(encoding="utf-8")
    restore = (ROOT / "docs/runbooks/backup-restore.md").read_text(encoding="utf-8")
    for text in (runbook, adr):
        assert "ITSM_OI_ENABLED" in text
        assert "0.9.0-phase9" in text
        assert "Phase 10" in text
        assert "Helix" not in text
        assert "Grafana" in text
        assert "GPU" in text
        assert "mocked" in text.lower()
    assert "15-minute soak" in runbook
    assert "GitHub Actions" in runbook
    assert "intelligence.*" in restore
    assert "ITSM_OI_ENABLED" in restore
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "15-minute" not in ci
    assert "500/sec" not in ci
    env = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "ITSM_OI_ENABLED=" in env
    assert "ITSM_OI_ENABLED=1" not in env
