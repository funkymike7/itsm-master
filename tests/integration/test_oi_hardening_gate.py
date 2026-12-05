"""OI Phase 8 isolation, redaction, outbox, audit, and flag rollback."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from tests.conftest import sqlalchemy_to_psycopg

from itsm_api.errors import load_openapi
from itsm_api.lab import PLATFORM_ACTOR_ID, TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.main import app
from itsm_api.modules.events.graph import create_relationship
from itsm_api.modules.events.service import ingest_event
from itsm_api.modules.intelligence.common import IntelligenceValidationError
from itsm_api.modules.intelligence.flags import OI_ENABLED_ENV
from itsm_api.modules.intelligence.hardening import (
    enqueue_oi_notification,
    export_intelligence,
    search_definitions,
)
from itsm_api.modules.intelligence.identify import identify_event
from itsm_api.modules.intelligence.scheduler import create_schedule, tick_due_schedules
from itsm_api.modules.outbox.publisher import MemoryBroker, drain
from itsm_api.tenancy import set_tenant_guc, set_tenant_guc_psycopg

ISSUER = "http://127.0.0.1:8080/realms/itsm"
AUDIENCE = "itsm-api"

pytestmark = pytest.mark.integration

OI_FORCE_TABLES = (
    "intelligence.definitions",
    "intelligence.assessments",
    "intelligence.agent_schedules",
    "intelligence.remediation_suggestions",
    "events.relationships",
)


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


def _engine():
    return create_engine(os.environ["DATABASE_URL"])


def _token(
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    sub: str = "lab-alpha-agent",
    roles: list[str] | None = None,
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
            "realm_access": {"roles": roles or ["engineer"]},
        },
        keys.private_key,  # type: ignore[arg-type]
        algorithm="RS256",
        headers={"kid": keys.kid},
    )


def _auth(
    keys: RsaKeys,
    *,
    tenant_id: UUID = TENANT_ALPHA_ID,
    sub: str = "lab-alpha-agent",
    roles: list[str] | None = None,
) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {_token(keys, tenant_id=tenant_id, sub=sub, roles=roles)}"
    }


def _ingest(conn, *, tenant_id: UUID, body: dict) -> dict:
    created, inserted = ingest_event(
        conn,
        tenant_id=tenant_id,
        actor="lab-alpha-agent" if tenant_id == TENANT_ALPHA_ID else "lab-beta-agent",
        body=body,
        idempotency_key=f"idem-{uuid4().hex}",
    )
    assert inserted is True
    return created


def _insert_definition(conn, *, tenant_id: UUID, error_code: str, product: str) -> UUID:
    def_id = uuid4()
    rev_id = uuid4()
    now = datetime.now(UTC)
    display = f"OI-ISO-{uuid4().hex[:8]}"
    conn.execute(
        text(
            """
            INSERT INTO intelligence.definitions (
                id, tenant_id, display_id, source_file, row_hash, family,
                product_label, lifecycle, current_revision_id,
                created_at, created_by, updated_at, updated_by
            ) VALUES (
                :id, :tenant_id, :display_id, 'iso_list.txt', :row_hash, 'lab',
                :product, 'draft', :rev_id,
                :now, :actor, :now, :actor
            )
            """
        ),
        {
            "id": def_id,
            "tenant_id": tenant_id,
            "display_id": display,
            "row_hash": uuid4().hex,
            "product": product,
            "rev_id": rev_id,
            "now": now,
            "actor": PLATFORM_ACTOR_ID,
        },
    )
    conn.execute(
        text(
            """
            INSERT INTO intelligence.definition_revisions (
                id, tenant_id, definition_id, revision, error_code,
                message_pattern, category, suggested_severity, probable_cause,
                recommended_action, auto_remediation, raw_fields,
                created_at, created_by
            ) VALUES (
                :id, :tenant_id, :definition_id, 1, :error_code,
                :pattern, 'lab', 'warning', 'lab isolation fixture',
                'do not execute', 'NO', CAST('{}' AS jsonb),
                :now, :actor
            )
            """
        ),
        {
            "id": rev_id,
            "tenant_id": tenant_id,
            "definition_id": def_id,
            "error_code": error_code,
            "pattern": f"isolation sentinel {error_code}",
            "now": now,
            "actor": PLATFORM_ACTOR_ID,
        },
    )
    return def_id


def test_cross_tenant_search_vector_graph_export_and_worker(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    engine = _engine()
    code = f"ISO{uuid4().hex[:8].upper()}"
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_BETA_ID)
        beta_def = _insert_definition(
            conn, tenant_id=TENANT_BETA_ID, error_code=code, product="Beta Isolation DB"
        )
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        alpha_event = _ingest(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            body={
                "source": "synthetic_lab",
                "external_id": f"iso-{uuid4().hex[:8]}",
                "event_class": "alert",
                "severity": "MAJOR",
                "short_description": "PostgreSQL connection exhaustion",
                "original_message": "FATAL: too many connections for role",
                "error_code": "53300",
                "error_namespace": "SQLSTATE",
                "platform": "PostgreSQL",
            },
        )
        vector_event = _ingest(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            body={
                "source": "synthetic_lab",
                "external_id": f"vec-{uuid4().hex[:8]}",
                "event_class": "alert",
                "severity": "warning",
                "short_description": f"isolation sentinel {code}",
                "error_code": code,
                "platform": "Beta Isolation DB",
            },
        )
        identified = identify_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=UUID(alpha_event["id"]),
            actor="lab-alpha-agent",
        )
        assert identified["decision"] in {"IDENTIFIED", "AMBIGUOUS", "UNKNOWN"}
        leaked = identify_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=UUID(vector_event["id"]),
            actor="lab-alpha-agent",
        )
        assert leaked["matched_definition_id"] != str(beta_def)
        assert all(
            str(row.get("definition_id")) != str(beta_def)
            for row in leaked.get("candidates") or []
        )
        hits = search_definitions(conn, TENANT_ALPHA_ID, "PostgreSQL")
        assert hits
        assert all(row["lifecycle"] == "draft" for row in hits)
        beta_hits = search_definitions(conn, TENANT_ALPHA_ID, "Beta Isolation DB")
        assert all(row["id"] != str(beta_def) for row in beta_hits)
        create_relationship(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor="lab-alpha-agent",
            body={
                "source_event_id": alpha_event["id"],
                "target_event_id": vector_event["id"],
                "relationship_type": "CAUSES",
                "status": "ACTIVE",
            },
        )
        exported = export_intelligence(conn, TENANT_ALPHA_ID)
        assert exported["tenant_id"] == str(TENANT_ALPHA_ID)
        assert exported["live_execute"] is False
        assert exported["gpu"] is False
        set_tenant_guc(conn, TENANT_BETA_ID)
        due = datetime.now(UTC) - timedelta(minutes=1)
        beta_schedule = create_schedule(
            conn,
            tenant_id=TENANT_BETA_ID,
            actor="lab-beta-agent",
            body={
                "job_type": "unknown_event_analysis",
                "next_run_at": due,
                "budget_units": 5,
            },
            now=due,
        )
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        tick_due_schedules(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor="lab-alpha-agent",
            now=datetime.now(UTC),
            execute=True,
        )
        beta_schedule_id = beta_schedule["id"]

    search = api_client.get(
        "/api/v1/intelligence/definitions",
        headers=_auth(rsa_keys),
        params={"q": "PostgreSQL"},
    )
    assert search.status_code == 200, search.text
    assert search.json()["knowledge_articles"] is False
    ids = {row["id"] for row in search.json()["data"]}
    assert str(beta_def) not in ids

    beta_search = api_client.get(
        "/api/v1/intelligence/definitions",
        headers=_auth(
            rsa_keys,
            tenant_id=TENANT_BETA_ID,
            sub="lab-beta-agent",
        ),
        params={"q": "Beta Isolation DB"},
    )
    assert beta_search.status_code == 200, beta_search.text
    beta_ids = {row["id"] for row in beta_search.json()["data"]}
    assert str(beta_def) in beta_ids
    assert str(beta_def) not in ids
    alpha_display = {row["display_id"] for row in search.json()["data"]}
    beta_display = {row["display_id"] for row in beta_search.json()["data"]}
    assert alpha_display.isdisjoint(beta_display)

    graph = api_client.get(
        f"/api/v1/events/{alpha_event['id']}",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
        params={"include": "graph,intelligence"},
    )
    assert graph.status_code == 404

    alpha_graph = api_client.get(
        f"/api/v1/events/{alpha_event['id']}",
        headers=_auth(rsa_keys),
        params={"include": "graph,intelligence"},
    )
    assert alpha_graph.status_code == 200, alpha_graph.text
    body = alpha_graph.json()
    assert "relationships" in body["graph"]
    assert "assessments" in body["intelligence"]

    alpha_export = api_client.get(
        "/api/v1/intelligence/export",
        headers=_auth(rsa_keys),
    )
    assert alpha_export.status_code == 200, alpha_export.text
    assert alpha_export.json()["tenant_id"] == str(TENANT_ALPHA_ID)
    beta_export = api_client.get(
        "/api/v1/intelligence/export",
        headers=_auth(rsa_keys, tenant_id=TENANT_BETA_ID, sub="lab-beta-agent"),
    )
    assert beta_export.status_code == 200, beta_export.text
    alpha_assessment_ids = {row["id"] for row in alpha_export.json()["assessments"]}
    beta_assessment_ids = {row["id"] for row in beta_export.json()["assessments"]}
    assert alpha_assessment_ids.isdisjoint(beta_assessment_ids)

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as app_conn:
        set_tenant_guc_psycopg(app_conn, TENANT_BETA_ID)
        beta_runs = app_conn.execute(
            "SELECT count(*) FROM intelligence.agent_runs WHERE schedule_id = %s",
            [beta_schedule_id],
        ).fetchone()
        assert beta_runs is not None and beta_runs[0] == 0

    migrator = create_engine(os.environ["DATABASE_MIGRATOR_URL"])
    with migrator.begin() as conn:
        conn.execute(
            text("DELETE FROM intelligence.agent_schedules WHERE id = :id"),
            {"id": beta_schedule_id},
        )
        conn.execute(
            text("DELETE FROM intelligence.definition_revisions WHERE definition_id = :id"),
            {"id": beta_def},
        )
        conn.execute(
            text("DELETE FROM intelligence.definitions WHERE id = :id"),
            {"id": beta_def},
        )


def test_permission_matrix_and_flag_rollback(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    monkeypatch: pytest.MonkeyPatch,
    migrated_database: None,
) -> None:
    writer = _auth(rsa_keys, roles=["integration_writer"])
    denied = api_client.get("/api/v1/intelligence/definitions", headers=writer, params={"q": "x"})
    assert denied.status_code == 403, denied.text
    assert denied.json()["code"] == "oi_forbidden"

    execute = api_client.post(
        f"/api/v1/intelligence/remediations/{uuid4()}/execute",
        headers=_auth(rsa_keys, roles=["engineer"]),
        json={"target_id": "lab-r0"},
    )
    assert execute.status_code == 403, execute.text
    assert execute.json()["code"] == "oi_forbidden"

    engine = _engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        created = _ingest(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            body={
                "source": "synthetic_lab",
                "external_id": f"flag-{uuid4().hex[:8]}",
                "event_class": "alert",
                "severity": "warning",
                "short_description": "flag rollback probe",
            },
        )
        event_id = created["id"]

    monkeypatch.setenv(OI_ENABLED_ENV, "0")
    down = api_client.get(
        "/api/v1/intelligence/definitions",
        headers=_auth(rsa_keys),
        params={"q": "PostgreSQL"},
    )
    assert down.status_code == 503, down.text
    assert down.json()["code"] == "oi_disabled"

    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        with pytest.raises(IntelligenceValidationError) as cap:
            identify_event(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                event_id=UUID(event_id),
                actor="lab-alpha-agent",
            )
        assert cap.value.code == "oi_disabled"
        again, inserted = ingest_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor="lab-alpha-agent",
            body={
                "source": "synthetic_lab",
                "external_id": f"flag2-{uuid4().hex[:8]}",
                "event_class": "alert",
                "severity": "info",
                "short_description": "still ingesting",
            },
            idempotency_key=f"idem-{uuid4().hex}",
        )
        assert inserted is True
        assert again["id"]

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as app_conn:
        set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
        raw = app_conn.execute(
            "SELECT count(*) FROM events.raw WHERE tenant_id = %s",
            [TENANT_ALPHA_ID],
        ).fetchone()
        assert raw is not None and raw[0] >= 2

    monkeypatch.delenv(OI_ENABLED_ENV, raising=False)
    up = api_client.get(
        "/api/v1/intelligence/export",
        headers=_auth(rsa_keys),
    )
    assert up.status_code == 200, up.text


def test_redaction_audit_immutability_outbox_and_rls(
    migrated_database: None,
) -> None:
    engine = _engine()
    secret = f"hunter2-{uuid4().hex[:6]}"
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        created = _ingest(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            body={
                "source": "synthetic_lab",
                "external_id": f"redact-{uuid4().hex[:8]}",
                "event_class": "alert",
                "severity": "warning",
                "short_description": "auth probe",
                "original_message": f"password={secret} denied",
                "error_code": "53300",
                "platform": "PostgreSQL",
            },
        )
        result = identify_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=UUID(created["id"]),
            actor="lab-alpha-agent",
        )
        blob = json.dumps(result, default=str)
        assert secret not in blob
        notice_id = uuid4()
        enqueue_oi_notification(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_type="event.intelligence_completed",
            event_id=notice_id,
            aggregate_id=created["id"],
            payload={"event_id": created["id"], "secret": f"password={secret}"},
        )
        with pytest.raises(IntelligenceValidationError) as loop:
            enqueue_oi_notification(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                event_type="intelligence.assessment.created",
                event_id=uuid4(),
                aggregate_id=created["id"],
                consumed_type="event.intelligence_completed",
            )
        assert loop.value.code == "feedback_loop"
        broker = MemoryBroker()
        first = drain(conn, broker.publish)
        assert first >= 1
        second = drain(conn, broker.publish)
        assert second == 0
        keys = {key for key, _body in broker.published}
        assert any(str(TENANT_ALPHA_ID) in key for key in keys)
        assert all(str(TENANT_BETA_ID) not in key for key in keys)
        audit_id = conn.execute(
            text(
                """
                SELECT id FROM audit.events
                WHERE tenant_id = :tenant_id
                ORDER BY occurred_at DESC
                LIMIT 1
                """
            ),
            {"tenant_id": TENANT_ALPHA_ID},
        ).scalar_one()

    with pytest.raises(DBAPIError, match="permission denied|append-only"):
        with engine.begin() as conn:
            set_tenant_guc(conn, TENANT_ALPHA_ID)
            conn.execute(
                text("UPDATE audit.events SET summary = 'mutated' WHERE id = :id"),
                {"id": audit_id},
            )

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as app_conn:
        set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
        still = app_conn.execute(
            "SELECT summary FROM audit.events WHERE id = %s",
            [audit_id],
        ).fetchone()
        assert still is not None
        assert still[0] != "mutated"
        grants = app_conn.execute(
            """
            SELECT has_table_privilege('itsm_app', 'intelligence.assessments', 'UPDATE'),
                   has_table_privilege('itsm_app', 'intelligence.assessments', 'DELETE')
            """
        ).fetchone()
        assert grants is not None
        assert grants[0] is False
        assert grants[1] is False
        catalog = app_conn.execute(
            """
            SELECT n.nspname || '.' || c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname || '.' || c.relname = ANY(%s)
            """,
            [list(OI_FORCE_TABLES)],
        ).fetchall()
        names = {row[0] for row in catalog}
        assert set(OI_FORCE_TABLES) <= names
        for _name, enabled, forced in catalog:
            assert enabled is True
            assert forced is True
        app_conn.execute("SELECT set_config('app.tenant_id', '', true)")
        hidden = app_conn.execute("SELECT count(*) FROM intelligence.assessments").fetchone()
        assert hidden is not None and hidden[0] == 0


def test_openapi_unchanged_and_knowledge_search_excludes_oi_catalogs(
    api_client: TestClient,
    rsa_keys: RsaKeys,
    migrated_database: None,
) -> None:
    spec = load_openapi()
    assert spec["info"]["version"] == "0.9.0-phase9"
    paths = spec.get("paths") or {}
    assert not any("/intelligence/export" in path for path in paths)
    assert not any("/intelligence/definitions" in path for path in paths)
    search = api_client.post(
        "/api/v1/knowledge/search",
        headers=_auth(rsa_keys),
        json={"query": "PATROL Agent disconnected"},
    )
    assert search.status_code == 200, search.text
    hits = search.json()["data"]
    assert all(not str(row["display_id"]).startswith("OI-") for row in hits)
