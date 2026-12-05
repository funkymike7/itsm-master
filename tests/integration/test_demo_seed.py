"""ITSM-SEED-001: live-screen demo records exist after seed and survive a second seed."""

from __future__ import annotations

import os

import psycopg
import pytest
from tests.conftest import sqlalchemy_to_psycopg

from itsm_api.devseed import seed
from itsm_api.lab import (
    SEED_CONNECTOR_KEYS,
    SEED_EVENT_KEYS,
    SEED_INCIDENT_KEYS,
    SEED_OFFERING_KEYS,
    SEED_REQUEST_KEYS,
    SEED_TARGET_KEYS,
    SEED_WINDOW_KEY,
    TENANT_ALPHA_ID,
    TENANT_BETA_ID,
)

pytestmark = pytest.mark.integration


def _migrator_url() -> str:
    return os.environ["DATABASE_MIGRATOR_URL"]


def _keys(conn: psycopg.Connection, sql: str) -> set[str]:
    return {row[0] for row in conn.execute(sql).fetchall()}


@pytest.mark.integration
def test_demo_seed_is_idempotent_and_fills_live_screens(migrated_database: None) -> None:
    migrator = _migrator_url()
    seed(migrator)
    seed(migrator)

    url = sqlalchemy_to_psycopg(migrator)
    with psycopg.connect(url) as conn:
        incidents = _keys(conn, "SELECT key FROM incident.idempotency_keys")
        events = _keys(conn, "SELECT key FROM events.idempotency_keys")
        offerings = _keys(conn, "SELECT key FROM catalog.idempotency_keys")
        requests = _keys(conn, "SELECT key FROM request.idempotency_keys")
        connectors = _keys(conn, "SELECT key FROM integration.connector_idempotency_keys")
        targets = _keys(conn, "SELECT key FROM integration.target_idempotency_keys")
        windows = _keys(conn, "SELECT key FROM events.window_idempotency_keys")
        modes = {
            row[0]
            for row in conn.execute(
                """
                SELECT DISTINCT c.mode
                FROM integration.connectors c
                JOIN integration.connector_idempotency_keys k
                  ON k.tenant_id = c.tenant_id AND k.connector_id = c.id
                WHERE k.key LIKE 'seed-con-%'
                """
            ).fetchall()
        }
        environments = {
            row[0]
            for row in conn.execute(
                """
                SELECT DISTINCT t.environment
                FROM integration.targets t
                JOIN integration.target_idempotency_keys k
                  ON k.tenant_id = t.tenant_id AND k.target_id = t.id
                WHERE k.key LIKE 'seed-tgt-%'
                """
            ).fetchall()
        }
        alpha_summaries = {
            row[0]
            for row in conn.execute(
                "SELECT summary FROM incident.incidents WHERE tenant_id = %s",
                (TENANT_ALPHA_ID,),
            ).fetchall()
        }
        beta_offerings = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM catalog.offerings WHERE tenant_id = %s",
                (TENANT_BETA_ID,),
            ).fetchall()
        }
        published_forms = conn.execute(
            """
            SELECT count(*) FROM catalog.form_revisions
            WHERE lifecycle = 'published'
            """
        ).fetchone()
        assert published_forms is not None
        alpha_report_rows = conn.execute(
            """
            SELECT count(*) FROM reporting.lab_daily_metrics
            WHERE tenant_id = %s
            """,
            (TENANT_ALPHA_ID,),
        ).fetchone()
        assert alpha_report_rows is not None
        alpha_report_keys = {
            row[0]
            for row in conn.execute(
                """
                SELECT DISTINCT metric_key FROM reporting.lab_daily_metrics
                WHERE tenant_id = %s
                """,
                (TENANT_ALPHA_ID,),
            ).fetchall()
        }

    assert set(SEED_INCIDENT_KEYS) <= incidents
    assert set(SEED_EVENT_KEYS) <= events
    assert set(SEED_OFFERING_KEYS) <= offerings
    assert set(SEED_REQUEST_KEYS) <= requests
    assert set(SEED_CONNECTOR_KEYS) <= connectors
    assert set(SEED_TARGET_KEYS) <= targets
    assert SEED_WINDOW_KEY in windows
    assert modes == {"mock"}
    assert environments == {"lab"}
    assert "Lab monitoring workload memory pressure" in alpha_summaries
    assert "Lab monitoring onboarding" in beta_offerings
    assert int(published_forms[0]) >= 3
    assert int(alpha_report_rows[0]) >= 5
    assert {
        "open_incidents",
        "sla_timers",
        "sla_breaches",
        "open_events",
        "oi_assessments",
    } <= alpha_report_keys
