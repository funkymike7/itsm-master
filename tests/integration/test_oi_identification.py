"""Identify events against unpublished OI definitions. No Execute. No new routes."""

from __future__ import annotations

import os
from uuid import UUID, uuid4

import psycopg
import pytest
from sqlalchemy import create_engine, text
from tests.conftest import sqlalchemy_to_psycopg

from itsm_api.errors import load_openapi
from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.modules.ai.types import ProviderOutageError
from itsm_api.modules.events.service import ingest_event
from itsm_api.modules.intelligence.identify import (
    identify_event,
    list_assessments_for_event,
)
from itsm_api.tenancy import set_tenant_guc, set_tenant_guc_psycopg

pytestmark = pytest.mark.integration


def _engine():
    return create_engine(os.environ["DATABASE_URL"])


def _ingest(conn, body: dict) -> dict:
    created, inserted = ingest_event(
        conn,
        tenant_id=TENANT_ALPHA_ID,
        actor="lab-alpha-agent",
        body=body,
        idempotency_key=f"idem-{uuid4().hex}",
    )
    assert inserted is True
    return created


def test_scoped_code_collision_identifies_anthropic_not_cosmos(
    migrated_database: None,
) -> None:
    engine = _engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        created = _ingest(
            conn,
            {
                "source": "synthetic_lab",
                "external_id": f"rate-{uuid4().hex[:12]}",
                "event_class": "alert",
                "severity": "warning",
                "short_description": "Anthropic API Rate limit error",
                "original_message": "Rate limit error: too many requests",
                "error_code": "429",
                "platform": "Anthropic API",
            },
        )
        result = identify_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=UUID(created["id"]),
            actor="lab-alpha-agent",
        )
        assert result["decision"] == "IDENTIFIED"
        assert result["llm_score"] is None
        assert result["llm_status"] == "abstained"
        assert result["auto_remediation"] in {"NO", "REVIEW", "CONDITIONAL"}
        assert result["scorecards"]["definition_quality"]["score"] is None
        assert result["scorecards"]["remediation_suitability"]["score"] is None
        labels = [row["product_label"] for row in result["candidates"]]
        assert any(label == "Anthropic API" for label in labels)
        assert all("Cosmos" not in (label or "") for label in labels)
        matched = conn.execute(
            text(
                """
                SELECT d.product_label, r.error_code
                FROM intelligence.assessments a
                JOIN intelligence.definitions d
                  ON d.tenant_id = a.tenant_id AND d.id = a.matched_definition_id
                JOIN intelligence.definition_revisions r
                  ON r.tenant_id = a.tenant_id AND r.id = a.matched_revision_id
                WHERE a.id = :id
                """
            ),
            {"id": result["id"]},
        ).fetchone()
        assert matched is not None
        assert matched[0] == "Anthropic API"
        assert matched[1] == "429"


def test_postgres_53300_is_identified_and_reanalysis_preserves_history(
    migrated_database: None,
) -> None:
    engine = _engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        created = _ingest(
            conn,
            {
                "source": "synthetic_lab",
                "external_id": f"pg-{uuid4().hex[:12]}",
                "event_class": "alert",
                "severity": "MAJOR",
                "short_description": "PostgreSQL connection exhaustion",
                "original_message": "FATAL: too many connections for role",
                "error_code": "53300",
                "error_namespace": "SQLSTATE",
                "platform": "PostgreSQL",
            },
        )
        event_id = UUID(created["id"])
        first = identify_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=event_id,
            actor="lab-alpha-agent",
        )
        assert first["decision"] == "IDENTIFIED"
        assert float(first["evidence_coverage"]) >= 60.0
        assert float(first["confidence_margin"]) >= 10.0
        second = identify_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=event_id,
            actor="lab-alpha-agent",
        )
        assert second["decision"] == "IDENTIFIED"
        assert second["id"] != first["id"]
        rows = list_assessments_for_event(conn, TENANT_ALPHA_ID, event_id)
        assert len(rows) == 2
        assert {str(row["id"]) for row in rows} == {first["id"], second["id"]}


def test_low_coverage_event_is_not_identified(migrated_database: None) -> None:
    engine = _engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        created = _ingest(
            conn,
            {
                "source": "synthetic_lab",
                "external_id": f"unk-{uuid4().hex[:12]}",
                "event_class": "alert",
                "severity": "info",
                "summary": "lab unique unscoped whisper zzz-oi-003",
            },
        )
        result = identify_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=UUID(created["id"]),
            actor="lab-alpha-agent",
        )
        assert result["decision"] in {"UNKNOWN", "AMBIGUOUS"}
        assert result["decision"] != "IDENTIFIED"
        failed = identify_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=uuid4(),
            actor="lab-alpha-agent",
        )
        assert failed["decision"] == "FAILED"
        assert failed["id"] is None
        coverage = float(result["evidence_coverage"] or 0)
        if result["candidates"]:
            assert coverage < 90.0


def test_provider_outage_abstains_without_fabricating_llm_score(
    migrated_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = _engine()

    def outage_complete(**_kwargs):
        raise ProviderOutageError("mock provider outage")

    monkeypatch.setattr(
        "itsm_api.modules.intelligence.identify.complete",
        outage_complete,
    )
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        created = _ingest(
            conn,
            {
                "source": "synthetic_lab",
                "external_id": f"out-{uuid4().hex[:12]}",
                "event_class": "alert",
                "severity": "warning",
                "short_description": "Anthropic API Rate limit error",
                "original_message": "Rate limit error",
                "error_code": "429",
                "platform": "Anthropic API",
            },
        )
        result = identify_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=UUID(created["id"]),
            actor="lab-alpha-agent",
        )
        assert result["llm_status"] == "outage"
        assert result["llm_score"] is None
        assert result["decision"] in {"IDENTIFIED", "AMBIGUOUS"}
        assert result["scorecards"]["identification"]["factors"].get("llm") is None
        executions = conn.execute(text("SELECT count(*) FROM automation.executions")).scalar_one()
        assert executions == 0


def test_beta_cannot_read_alpha_assessments(
    migrated_database: None,
) -> None:
    engine = _engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        created = _ingest(
            conn,
            {
                "source": "synthetic_lab",
                "external_id": f"rls-{uuid4().hex[:12]}",
                "event_class": "alert",
                "severity": "warning",
                "short_description": "Anthropic API Rate limit error",
                "original_message": "Rate limit error",
                "error_code": "429",
                "platform": "Anthropic API",
            },
        )
        result = identify_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=UUID(created["id"]),
            actor="lab-alpha-agent",
        )
        assert result["id"] is not None
        assessment_id = result["id"]

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as app_conn:
        set_tenant_guc_psycopg(app_conn, TENANT_BETA_ID)
        beta = app_conn.execute(
            "SELECT count(*) FROM intelligence.assessments WHERE id = %s",
            [assessment_id],
        ).fetchone()
        assert beta is not None
        assert beta[0] == 0
        set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
        alpha = app_conn.execute(
            "SELECT count(*) FROM intelligence.assessments WHERE id = %s",
            [assessment_id],
        ).fetchone()
        assert alpha is not None
        assert alpha[0] == 1


def test_openapi_unchanged_and_no_identification_route(migrated_database: None) -> None:
    spec = load_openapi()
    assert spec["info"]["version"] == "0.9.0-phase9"
    paths = spec.get("paths") or {}
    assert not any("identification" in path for path in paths)
    assert not any("/intelligence/assessments" in path for path in paths)
