"""Alpha seed loads unpublished OI definitions. Not /knowledge. No Execute."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm
from sqlalchemy import create_engine, text

from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.main import app
from itsm_api.modules.intelligence.import_catalog import import_catalogs
from itsm_api.modules.intelligence.types import (
    AUTO_REMEDIATION_VALUES,
    EXPECTED_AUTO_REMEDIATION,
    EXPECTED_FILE_COUNTS,
    EXPECTED_TOTAL,
    LIFECYCLE_DRAFT,
    packaged_catalog_dir,
)
from itsm_api.tenancy import set_tenant_guc_psycopg

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"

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


@pytest.fixture
def api_client(monkeypatch: pytest.MonkeyPatch, rsa_keys: RsaKeys) -> TestClient:
    monkeypatch.setenv("OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("OIDC_AUDIENCE", AUDIENCE)
    monkeypatch.setenv(
        "OIDC_JWKS_URL",
        "http://127.0.0.1:8080/realms/itsm/protocol/openid-connect/certs",
    )

    def fake_jwks() -> dict:
        return {"keys": [rsa_keys.jwk]}

    monkeypatch.setattr("itsm_api.deps.fetch_jwks", fake_jwks)
    return TestClient(app)


@pytest.fixture
def app_conn(migrated_database: None):
    from tests.conftest import sqlalchemy_to_psycopg

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as conn:
        yield conn


def _token(
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    sub: str = "lab-alpha-agent",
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


def _auth(keys: RsaKeys, *, tenant_id: UUID = TENANT_ALPHA_ID) -> dict[str, str]:
    sub = "lab-beta-agent" if tenant_id == TENANT_BETA_ID else "lab-alpha-agent"
    return {"Authorization": f"Bearer {_token(keys, tenant_id=tenant_id, sub=sub)}"}


def test_seed_imports_draft_definitions_not_knowledge_articles(
    app_conn: psycopg.Connection,
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
    definitions = app_conn.execute(
        """
        SELECT count(*), count(*) FILTER (WHERE lifecycle = %s)
        FROM intelligence.definitions
        """,
        [LIFECYCLE_DRAFT],
    ).fetchone()
    assert definitions is not None
    assert definitions[0] == EXPECTED_TOTAL
    assert definitions[1] == EXPECTED_TOTAL
    articles = app_conn.execute(
        "SELECT count(*) FROM knowledge.articles WHERE display_id LIKE 'OI-%'"
    ).fetchone()
    assert articles is not None
    assert articles[0] == 0
    auto = dict(
        app_conn.execute(
            """
            SELECT auto_remediation, count(*)
            FROM intelligence.definition_revisions
            GROUP BY auto_remediation
            """
        ).fetchall()
    )
    assert auto == EXPECTED_AUTO_REMEDIATION
    assert set(auto) <= set(AUTO_REMEDIATION_VALUES)
    ibm_i = app_conn.execute(
        """
        SELECT family, lifecycle FROM intelligence.definitions
        WHERE product_label = 'IBM i'
        """
    ).fetchall()
    assert ibm_i
    assert all(row[0] == "unix" and row[1] == LIFECYCLE_DRAFT for row in ibm_i)
    files = dict(
        app_conn.execute(
            """
            SELECT source_file, count(*)
            FROM intelligence.definitions
            GROUP BY source_file
            """
        ).fetchall()
    )
    assert files == EXPECTED_FILE_COUNTS

    search = api_client.post(
        "/api/v1/knowledge/search",
        headers=_auth(rsa_keys),
        json={"query": "PATROL Agent disconnected"},
    )
    assert search.status_code == 200, search.text
    hits = search.json()["data"]
    assert all(not str(row["display_id"]).startswith("OI-") for row in hits)

    listed = api_client.get(
        "/api/v1/knowledge/articles",
        headers=_auth(rsa_keys),
        params={"page[size]": "200"},
    )
    assert listed.status_code == 200, listed.text
    assert all(not str(row["display_id"]).startswith("OI-") for row in listed.json()["data"])


def test_reimport_is_idempotent_and_quarantines_malformed(
    migrated_database: None,
    tmp_path: Path,
) -> None:
    engine = create_engine(os.environ["DATABASE_MIGRATOR_URL"])
    with engine.begin() as conn:
        report = import_catalogs(conn, TENANT_ALPHA_ID, actor="platform.seed")
        assert report.accepted == EXPECTED_TOTAL
        assert report.inserted == 0
        assert report.skipped_existing == EXPECTED_TOTAL
        assert report.quarantined == 0
        count = conn.execute(text("SELECT count(*) FROM intelligence.definitions")).scalar_one()
        assert count == EXPECTED_TOTAL

    catalog_copy = tmp_path
    for src in packaged_catalog_dir().glob("*_list.txt"):
        dest = catalog_copy / src.name
        dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    linux = catalog_copy / "linux_list.txt"
    linux.write_text(
        linux.read_text(encoding="utf-8").replace(
            "END_RECORDS",
            "TOO|FEW|FIELDS\nEND_RECORDS",
        ),
        encoding="utf-8",
    )
    with engine.begin() as conn:
        before = conn.execute(
            text("SELECT count(*) FROM intelligence.import_quarantine")
        ).scalar_one()
        report = import_catalogs(
            conn,
            TENANT_ALPHA_ID,
            actor="platform.seed",
            catalog_dir=catalog_copy,
        )
        assert report.quarantined == 1
        after = conn.execute(
            text("SELECT count(*) FROM intelligence.import_quarantine")
        ).scalar_one()
        assert after == before + 1
        still = conn.execute(text("SELECT count(*) FROM intelligence.definitions")).scalar_one()
        assert still == EXPECTED_TOTAL
        reason = conn.execute(
            text(
                """
                SELECT reason, raw_line FROM intelligence.import_quarantine
                ORDER BY created_at DESC, line_number DESC
                LIMIT 1
                """
            )
        ).fetchone()
        assert reason is not None
        assert reason[0] == "field_count"
        assert "TOO|FEW|FIELDS" in reason[1]


def test_beta_cannot_read_alpha_definitions(
    app_conn: psycopg.Connection,
    migrated_database: None,
) -> None:
    set_tenant_guc_psycopg(app_conn, TENANT_BETA_ID)
    beta = app_conn.execute("SELECT count(*) FROM intelligence.definitions").fetchone()
    assert beta is not None
    assert beta[0] == 0
    set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
    alpha = app_conn.execute("SELECT count(*) FROM intelligence.definitions").fetchone()
    assert alpha is not None
    assert alpha[0] == EXPECTED_TOTAL


def test_import_does_not_create_executions(
    app_conn: psycopg.Connection,
    migrated_database: None,
) -> None:
    set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
    executions = app_conn.execute("SELECT count(*) FROM automation.executions").fetchone()
    assert executions is not None
    assert executions[0] == 0
    fingerprint = app_conn.execute(
        """
        SELECT indexname FROM pg_indexes
        WHERE schemaname = 'events' AND indexname = 'events_n_fingerprint_uidx'
        """
    ).fetchone()
    assert fingerprint is not None
