"""Phase 9 exit gates. Still a lab/pilot. Execute stays R0/R1 mock."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import jwt
import pytest
import yaml
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

from itsm_api.lab import TENANT_ALPHA_ID
from itsm_api.main import app

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"
ROOT = Path(__file__).resolve().parents[2]
LAB_PACKAGE_VERSION = "0.9.0-phase9"


@dataclass(frozen=True)
class RsaKeys:
    private_key: object
    jwk: dict
    kid: str = "lab-test-key"


@pytest.fixture(scope="module")
def rsa_keys() -> RsaKeys:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = "lab-test-key"
    jwk["alg"] = "RS256"
    jwk["use"] = "sig"
    return RsaKeys(private_key=private_key, jwk=jwk)


@pytest.fixture
def api_client(monkeypatch: pytest.MonkeyPatch, rsa_keys: RsaKeys) -> TestClient:
    monkeypatch.setenv("OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("OIDC_AUDIENCE", AUDIENCE)
    monkeypatch.setenv(
        "OIDC_JWKS_URL",
        "http://127.0.0.1:8080/realms/itsm/protocol/openid-connect/certs",
    )
    monkeypatch.setattr("itsm_api.deps.fetch_jwks", lambda: {"keys": [rsa_keys.jwk]})
    return TestClient(app)


def _token(
    keys: RsaKeys, *, tenant_id: UUID = TENANT_ALPHA_ID, sub: str = "lab-alpha-agent"
) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": sub,
            "email": "alpha.agent@lab.itsm.local",
            "tenant_id": str(tenant_id),
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=5)).timestamp()),
            "realm_access": {"roles": ["engineer"]},
        },
        keys.private_key,  # type: ignore[arg-type]
        algorithm="RS256",
        headers={"kid": keys.kid},
    )


@pytest.mark.unit
def test_phase9_exit_docs_and_file_gates() -> None:
    operations = (ROOT / "docs/runbooks/operations.md").read_text(encoding="utf-8")
    assert LAB_PACKAGE_VERSION in operations
    assert "not production" in operations.lower()
    assert "ITSM_RATE_LIMIT_POST" in operations
    assert "ITSM_RATE_LIMIT_GET" in operations
    assert "ITSM_EVENT_HMAC_SECRET" in operations
    assert "ITSM_LIVE_" in operations
    assert "/metrics" in operations
    assert "loopback" in operations.lower()
    assert "DISABLE" in operations and "RLS" in operations
    assert "live" in operations.lower() and "execute" in operations.lower()
    assert "docker compose stop api" in operations
    assert "independent security review" in operations.lower()
    assert "deferred" in operations.lower()
    assert "ITIL" in operations
    assert "package" in operations.lower()

    trace = (ROOT / "docs/traceability.md").read_text(encoding="utf-8")
    assert "coverage_matrix.yaml" in trace
    assert "ITSM-PLT-001" in trace
    assert "ITSM-FBK-001" in trace
    assert "ITSM-FIX-001" in trace
    assert "ITSM-PKG-001" in trace
    assert "ITSM-OPS-001" in trace
    assert "test_phase9_pilot.py" in trace
    assert "skip" in trace.lower()
    assert "D93" in trace
    assert "ITIL" in trace
    assert "model correctness" in trace.lower()

    adr = (ROOT / "docs/adr/0025-phase9-exit.md").read_text(encoding="utf-8")
    assert "not production" in adr.lower()
    assert "D93" in adr
    assert LAB_PACKAGE_VERSION in adr
    assert "Phase 10" in adr

    charter = (ROOT / "docs/runbooks/pilot.md").read_text(encoding="utf-8")
    assert "operations.md" in charter
    assert "traceability.md" in charter
    assert "Do not start Phase 10" in charter

    openapi = yaml.safe_load(
        (ROOT / "packages/api-contracts/openapi.yaml").read_text(encoding="utf-8")
    )
    assert openapi["info"]["version"] == LAB_PACKAGE_VERSION
    paths = openapi.get("paths") or {}
    assert "/api/v1/executions/live" not in paths
    assert "/executions/live" not in paths
    summary = openapi["info"]["summary"]
    assert "lab/pilot" in summary
    assert "execute-on-live" in summary
    assert "Grafana/obs stays off" in summary
    assert "deferred" in summary.lower()

    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    assert "grafana" not in compose["services"]
    assert "valkey" not in compose["services"]
    assert not (ROOT / "infrastructure/helm").exists()

    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "docker compose build api web" in ci
    assert "docker login" not in ci.lower()
    assert "Restore drill" in ci
    assert "Unauthenticated a11y" in ci

    assert (ROOT / "tests/integration/test_rls_catalog.py").is_file()
    assert (ROOT / "tests/integration/test_security_hardening.py").is_file()
    assert (ROOT / "tests/integration/test_restore_drill.py").is_file()
    assert (ROOT / "tests/performance/test_lab_load.py").is_file()
    assert (ROOT / "apps/web/tests/a11y.spec.ts").is_file()
    assert (ROOT / "tests/evals/fixtures/cases.json").is_file()
    assert (ROOT / ".github/ISSUE_TEMPLATE/lab-defect.yml").is_file()
    assert (ROOT / ".github/ISSUE_TEMPLATE/safety.yml").is_file()
    assert (ROOT / "SECURITY.md").is_file()
    assert (ROOT / "CHANGELOG.md").is_file()
    assert LAB_PACKAGE_VERSION in (ROOT / "NOTICE").read_text(encoding="utf-8")

    sbom = json.loads((ROOT / ".github/sbom/itsm-master.cdx.json").read_text(encoding="utf-8"))
    assert "x-itsm-stub" not in sbom

    ibmi = (ROOT / "tests/unit/test_ibmi_live_skip.py").read_text(encoding="utf-8")
    assert "ITSM_LIVE_IBMI" in ibmi
    assert "skip" in ibmi.lower()

    hardening = (ROOT / "tests/integration/test_security_hardening.py").read_text(encoding="utf-8")
    assert "test_rate_limit_post_is_429" in hardening
    assert "test_webhook_hmac_ingest_replay_and_isolation" in hardening
    assert "test_concurrent_if_match_second_writer_412" in hardening

    matrix = yaml.safe_load((ROOT / "tests/evals/coverage_matrix.yaml").read_text(encoding="utf-8"))
    names = [row["name"] for row in matrix["scenarios"]]
    assert "Pilot closed-loop walkthrough" in names
    assert "Phase 9 exit" in names


@pytest.mark.integration
def test_phase9_exit_execute_stays_lab_mock(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    headers = {"Authorization": f"Bearer {_token(rsa_keys)}"}
    served = api_client.get("/openapi.json").json()
    assert served["info"]["version"] == LAB_PACKAGE_VERSION
    assert "/api/v1/executions/live" not in served["paths"]
    assert "deferred" in served["info"]["summary"].lower()

    live = api_client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": f"exe-{uuid4().hex}"},
        json={"target_id": "prod-host-1", "approval_id": str(uuid4())},
    )
    assert live.status_code in {400, 403, 409, 422}
    assert live.status_code != 201

    inventory = api_client.post(
        "/api/v1/executions",
        headers={**headers, "Idempotency-Key": f"exe-{uuid4().hex}"},
        json={"target_id": "lab-win-alpha", "approval_id": str(uuid4())},
    )
    assert inventory.status_code != 201
