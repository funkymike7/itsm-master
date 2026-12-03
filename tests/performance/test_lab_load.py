"""Lab load against the ASGI app. Budgets are lab/CI, not production SLOs."""

from __future__ import annotations

import asyncio
import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from itsm_api.lab import TENANT_ALPHA_ID
from itsm_api.main import app
from itsm_api.metrics import reset_metrics
from itsm_api.modules.security.ratelimit import reset_rate_limiter

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"
SUBJECTS = 20
# GitHub-hosted runners measured ~103ms p95 on concurrent /health after a
# full suite. Sequential samples plus this lab budget stay CI-stable.
HEALTH_BUDGET_S = 0.150
INCIDENTS_BUDGET_S = 0.300
DASHBOARD_BUDGET_S = 0.500
ERROR_RATE_BUDGET = 0.01

EVENT_BODY = {
    "source": "synthetic_lab",
    "event_class": "alert",
    "severity": "warning",
    "status": "open",
    "summary": "Lab load marker",
    "resource": {"identity": "ci-lab-workload"},
}

pytestmark = pytest.mark.integration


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


def _token(keys: RsaKeys, *, sub: str, tenant_id: UUID = TENANT_ALPHA_ID) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": sub,
            "email": f"{sub}@lab.itsm.local",
            "tenant_id": str(tenant_id),
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
            "realm_access": {"roles": ["engineer"]},
        },
        keys.private_key,  # type: ignore[arg-type]
        algorithm="RS256",
        headers={"kid": keys.kid},
    )


def _p95(samples: list[float]) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    index = min(len(ordered) - 1, max(0, math.ceil(0.95 * len(ordered)) - 1))
    return ordered[index]


async def _timed_get(
    client: httpx.AsyncClient, path: str, headers: dict[str, str] | None = None
) -> tuple[int, float]:
    started = asyncio.get_running_loop().time()
    response = await client.get(path, headers=headers)
    return response.status_code, asyncio.get_running_loop().time() - started


async def _timed_post_event(
    client: httpx.AsyncClient, headers: dict[str, str], sub: str
) -> tuple[int, float]:
    body = dict(EVENT_BODY)
    body["external_id"] = f"load-{sub}-{uuid4().hex[:10]}"
    started = asyncio.get_running_loop().time()
    response = await client.post(
        "/api/v1/events",
        headers={**headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
        json=body,
    )
    return response.status_code, asyncio.get_running_loop().time() - started


@pytest.mark.asyncio
async def test_lab_load_p95_budgets(
    monkeypatch: pytest.MonkeyPatch,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    monkeypatch.setenv("OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("OIDC_AUDIENCE", AUDIENCE)
    monkeypatch.setenv(
        "OIDC_JWKS_URL",
        "http://127.0.0.1:8080/realms/itsm/protocol/openid-connect/certs",
    )
    monkeypatch.setattr("itsm_api.deps.fetch_jwks", lambda: {"keys": [rsa_keys.jwk]})
    reset_metrics()
    reset_rate_limiter()
    tokens = [
        _token(rsa_keys, sub=f"load-alpha-{index:02d}") for index in range(SUBJECTS)
    ]
    health_samples: list[float] = []
    incident_samples: list[float] = []
    dashboard_samples: list[float] = []
    statuses: list[int] = []
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://127.0.0.1"
    ) as client:
        for _ in range(8):
            code, _elapsed = await _timed_get(client, "/health")
            assert code == 200
        # Sequential health: concurrent /health through BaseHTTPMiddleware
        # serializes on the anyio thread limiter and inflates p95 on GHA.
        for _ in range(20):
            code, elapsed = await _timed_get(client, "/health")
            statuses.append(code)
            health_samples.append(elapsed)
        gate = asyncio.Semaphore(SUBJECTS)

        async def mixed_one(token: str, sub: str) -> None:
            headers = {"Authorization": f"Bearer {token}"}
            async with gate:
                code, elapsed = await _timed_get(client, "/api/v1/incidents", headers)
                statuses.append(code)
                incident_samples.append(elapsed)
                code, elapsed = await _timed_get(
                    client, "/api/v1/dashboards/executive", headers
                )
                statuses.append(code)
                dashboard_samples.append(elapsed)
                code, elapsed = await _timed_post_event(client, headers, sub)
                statuses.append(code)

        await asyncio.gather(
            *[
                mixed_one(token, f"load-alpha-{index:02d}")
                for index, token in enumerate(tokens)
            ]
        )

    unexpected = [code for code in statuses if code >= 400 and code != 404]
    error_rate = len(unexpected) / max(1, len(statuses))
    assert _p95(health_samples) < HEALTH_BUDGET_S, _p95(health_samples)
    assert _p95(incident_samples) < INCIDENTS_BUDGET_S, _p95(incident_samples)
    assert _p95(dashboard_samples) < DASHBOARD_BUDGET_S, _p95(dashboard_samples)
    assert error_rate < ERROR_RATE_BUDGET, (error_rate, unexpected[:8])
    assert all(code < 500 for code in statuses)
