"""Phase 8 exit file gates. Live IBM i and live models stay skipped/disabled."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.unit


def test_phase8_artifacts_and_obs_remain_off() -> None:
    openapi = yaml.safe_load(
        (ROOT / "packages/api-contracts/openapi.yaml").read_text(encoding="utf-8")
    )
    assert openapi["info"]["version"] == "0.9.0-phase9"
    paths = openapi.get("paths") or {}
    assert "/api/v1/executions/live" not in paths
    assert "/executions/live" not in paths

    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    assert "grafana" not in services
    assert "loki" not in services
    assert "prometheus" not in services
    compose_text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "COMPOSE_PROFILES=obs" not in compose_text

    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "Restore drill" in ci
    assert "Unauthenticated a11y" in ci
    assert "uv run pytest -q" in ci
    assert (ROOT / "tests/performance/test_lab_load.py").is_file()
    assert (ROOT / "tests/integration/test_rls_catalog.py").is_file()
    assert (ROOT / "tests/integration/test_security_hardening.py").is_file()
    assert (ROOT / "tests/security/test_sbom_stub.py").is_file()
    assert (ROOT / "apps/web/tests/a11y.spec.ts").is_file()
    assert (ROOT / "tests/evals/fixtures/cases.json").is_file()

    sbom = json.loads((ROOT / ".github/sbom/itsm-master.cdx.json").read_text(encoding="utf-8"))
    assert "x-itsm-stub" not in sbom

    hardening = (ROOT / "tests/integration/test_security_hardening.py").read_text(
        encoding="utf-8"
    )
    assert "test_rate_limit_post_is_429" in hardening
    assert "test_webhook_hmac_ingest_replay_and_isolation" in hardening
    assert "test_concurrent_if_match_second_writer_412" in hardening
