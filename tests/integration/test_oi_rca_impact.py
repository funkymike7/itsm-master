"""RCA, impact, topology snapshots, and ITSM links. No Execute."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import psycopg
import pytest
from sqlalchemy import create_engine, text
from tests.conftest import sqlalchemy_to_psycopg

from itsm_api.errors import load_openapi
from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.modules.changes.service import create_change
from itsm_api.modules.cmdb.service import create_item, create_relationship
from itsm_api.modules.events.correlate import split_correlation_group
from itsm_api.modules.events.graph import create_relationship as create_event_edge
from itsm_api.modules.events.links import list_record_links, upsert_record_link
from itsm_api.modules.events.service import get_event, ingest_event
from itsm_api.modules.incidents.service import get_incident, transition_incident
from itsm_api.modules.intelligence.impact import assess_impact
from itsm_api.modules.intelligence.rca import assess_root_cause
from itsm_api.modules.problems.service import create_problem
from itsm_api.tenancy import set_tenant_guc, set_tenant_guc_psycopg

pytestmark = pytest.mark.integration


def _engine():
    return create_engine(os.environ["DATABASE_URL"])


def _ingest(conn, *, body: dict, tenant_id: UUID = TENANT_ALPHA_ID) -> dict:
    created, inserted = ingest_event(
        conn,
        tenant_id=tenant_id,
        actor="lab-alpha-agent" if tenant_id == TENANT_ALPHA_ID else "lab-beta-agent",
        body=body,
        idempotency_key=f"idem-{uuid4().hex}",
    )
    assert inserted is True
    return created


def _ci(conn, *, suffix: str, name: str, ci_class: str, attributes: dict | None = None) -> dict:
    return create_item(
        conn,
        tenant_id=TENANT_ALPHA_ID,
        actor="lab-alpha-agent",
        body={
            "name": name,
            "ci_class": ci_class,
            "source": "synthetic_lab",
            "external_id": f"ci-{suffix}",
            "lifecycle": "in_service",
            "attributes": attributes or {},
        },
        idempotency_key=f"ci-{suffix}-{uuid4().hex[:8]}",
    )


def _depends(conn, source: dict, target: dict) -> None:
    create_relationship(
        conn,
        tenant_id=TENANT_ALPHA_ID,
        actor="lab-alpha-agent",
        body={
            "from_item_id": source["id"],
            "to_item_id": target["id"],
            "rel_type": "depends_on",
            "source": "synthetic_lab",
        },
        idempotency_key=f"rel-{uuid4().hex}",
    )


def _edge(conn, source: dict, target: dict, relationship_type: str) -> dict:
    return create_event_edge(
        conn,
        tenant_id=TENANT_ALPHA_ID,
        actor="lab-alpha-agent",
        body={
            "source_event_id": source["id"],
            "target_event_id": target["id"],
            "relationship_type": relationship_type,
            "status": "ACTIVE",
            "creation_method": "MANUAL",
        },
    )


def _alert(
    external_id: str,
    summary: str,
    identity: str,
    *,
    severity: str = "major",
    status: str = "open",
    minutes_ago: int = 5,
    extra: dict | None = None,
) -> dict:
    body = {
        "source": "synthetic_lab",
        "external_id": external_id,
        "event_class": "alert",
        "severity": severity,
        "status": status,
        "summary": summary,
        "observed_at": (datetime.now(UTC) - timedelta(minutes=minutes_ago)).isoformat(),
        "resource": {"identity": identity},
    }
    if extra:
        body.update(extra)
    return body


def test_storage_database_application_synthetic_chain_keeps_alternative_root(
    migrated_database: None,
) -> None:
    engine = _engine()
    suffix = uuid4().hex[:8]
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        storage = _ci(conn, suffix=f"sa-{suffix}", name="storage", ci_class="host")
        database = _ci(conn, suffix=f"db-{suffix}", name="database", ci_class="database")
        application = _ci(
            conn, suffix=f"app-{suffix}", name="app", ci_class="application_service"
        )
        synthetic = _ci(conn, suffix=f"syn-{suffix}", name="synthetic", ci_class="software")
        _depends(conn, database, storage)
        _depends(conn, application, database)
        _depends(conn, synthetic, application)
        storage_evt = _ingest(
            conn,
            body=_alert(
                f"st-{suffix}",
                "storage latency",
                storage["external_id"],
                severity="critical",
                minutes_ago=20,
                extra={
                    "metrics": {"name": "disk_latency_ms", "value": 180},
                    "extensions": {"error_code": "EIO", "platform": "Linux storage"},
                },
            ),
        )
        database_evt = _ingest(
            conn,
            body=_alert(
                f"db-{suffix}",
                "database query latency",
                database["external_id"],
                minutes_ago=15,
                extra={"extensions": {"error_code": "53300", "platform": "PostgreSQL"}},
            ),
        )
        application_evt = _ingest(
            conn,
            body=_alert(
                f"ap-{suffix}",
                "application pool saturation",
                application["external_id"],
                minutes_ago=10,
            ),
        )
        synthetic_evt = _ingest(
            conn,
            body=_alert(
                f"sy-{suffix}",
                "synthetic login failure",
                synthetic["external_id"],
                severity="warning",
                minutes_ago=5,
            ),
        )
        alt_evt = _ingest(
            conn,
            body=_alert(
                f"alt-{suffix}",
                "recent change on the application",
                application["external_id"],
                severity="warning",
                minutes_ago=12,
            ),
        )
        _edge(conn, storage_evt, database_evt, "CAUSES")
        _edge(conn, storage_evt, database_evt, "PARENT_OF")
        _edge(conn, database_evt, application_evt, "CAUSES")
        _edge(conn, application_evt, synthetic_evt, "CAUSES")
        _edge(conn, alt_evt, application_evt, "POTENTIALLY_CAUSES")
        assessment = assess_root_cause(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=UUID(synthetic_evt["id"]),
            actor="lab-alpha-agent",
        )
        assert assessment["confirmed"] is False
        assert assessment["confirmation_owner"] == "problem"
        assert assessment["status"] in {"CANDIDATE", "HYPOTHESIS"}
        candidate_ids = {row["event_id"] for row in assessment["candidates"]}
        assert storage_evt["id"] in candidate_ids
        assert alt_evt["id"] in candidate_ids
        assert assessment["selected_event_id"] == storage_evt["id"]
        assert alt_evt["id"] in set(assessment["alternative_root_ids"])
        roles = {row["event_id"]: row["role"] for row in assessment["candidates"]}
        assert roles[storage_evt["id"]] == "underlying"
        identify_count = conn.execute(
            text("SELECT count(*) FROM intelligence.assessments WHERE event_id = :id"),
            {"id": synthetic_evt["id"]},
        ).scalar_one()
        assert int(identify_count) == 0


def test_redundant_resource_failure_is_not_outage(migrated_database: None) -> None:
    engine = _engine()
    suffix = uuid4().hex[:8]
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        storage_a = _ci(
            conn,
            suffix=f"ra-{suffix}",
            name="storage-a",
            ci_class="host",
            attributes={"redundancy_group": f"pair-{suffix}"},
        )
        storage_b = _ci(
            conn,
            suffix=f"rb-{suffix}",
            name="storage-b",
            ci_class="host",
            attributes={"redundancy_group": f"pair-{suffix}"},
        )
        database = _ci(conn, suffix=f"rdb-{suffix}", name="db", ci_class="database")
        _depends(conn, database, storage_a)
        _depends(conn, database, storage_b)
        failed = _ingest(
            conn,
            body=_alert(
                f"fail-{suffix}",
                "storage a down",
                storage_a["external_id"],
                severity="critical",
            ),
        )
        impact = assess_impact(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=UUID(failed["id"]),
            actor="lab-alpha-agent",
        )
        assert impact["redundancy_applied"] is True
        assert impact["outage"] is False
        assert impact["health_status"] in {"degraded", "ok"}
        peer_ids = {row["id"] for row in impact["healthy_redundant_peers"]}
        assert storage_b["id"] in peer_ids
        assert impact["affected_user_count"] is None
        assert impact["topology_snapshot_id"]


def test_unknown_user_impact_stays_null(migrated_database: None) -> None:
    engine = _engine()
    suffix = uuid4().hex[:8]
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        host = _ci(conn, suffix=f"uh-{suffix}", name="host", ci_class="host")
        event = _ingest(
            conn,
            body=_alert(f"u-{suffix}", "host warning", host["external_id"], severity="warning"),
        )
        impact = assess_impact(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=UUID(event["id"]),
            actor="lab-alpha-agent",
        )
        assert impact["affected_user_count"] is None
        assert impact["affected_customer_count"] is None
        assert impact["factor_scores"]["user_evidence"] is None


def test_one_incident_per_group_and_split_does_not_delete(
    migrated_database: None,
) -> None:
    engine = _engine()
    suffix = uuid4().hex[:8]
    identity = f"ci-share-{suffix}"
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        first = _ingest(
            conn,
            body=_alert(f"g1-{suffix}", "member one", identity, severity="critical"),
        )
        second = _ingest(
            conn,
            body=_alert(f"g2-{suffix}", "member two", identity, severity="major"),
        )
        assert first["correlation_group_id"]
        assert first["correlation_group_id"] == second["correlation_group_id"]
        group_id = UUID(first["correlation_group_id"])
        incident_id = conn.execute(
            text(
                """
                SELECT incident_id FROM events.correlation_groups
                WHERE tenant_id = :t AND id = :id
                """
            ),
            {"t": TENANT_ALPHA_ID, "id": group_id},
        ).scalar_one()
        assert incident_id is not None
        incident = get_incident(conn, TENANT_ALPHA_ID, incident_id)
        assert incident is not None
        links = list_record_links(conn, TENANT_ALPHA_ID, UUID(first["id"]))
        assert any(row["related_type"] == "INCIDENT" for row in links)
        second_incidents = conn.execute(
            text(
                """
                SELECT count(DISTINCT incident_id) FROM incident.event_links
                WHERE tenant_id = :t AND group_id = :id
                """
            ),
            {"t": TENANT_ALPHA_ID, "id": group_id},
        ).scalar_one()
        assert int(second_incidents) == 1
        split = split_correlation_group(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            group_id=group_id,
            event_ids=[UUID(second["id"])],
            actor="lab-alpha-agent",
        )
        still = get_incident(conn, TENANT_ALPHA_ID, incident_id)
        assert still is not None
        assert still["id"] == incident["id"]
        original = conn.execute(
            text(
                """
                SELECT incident_id FROM events.correlation_groups
                WHERE tenant_id = :t AND id = :id
                """
            ),
            {"t": TENANT_ALPHA_ID, "id": group_id},
        ).scalar_one()
        assert original == incident_id
        assert split["id"] != str(group_id)
        moved = get_event(conn, TENANT_ALPHA_ID, UUID(second["id"]))
        assert moved is not None
        assert moved["correlation_group_id"] == split["id"]


def test_parent_recovery_does_not_clear_child(migrated_database: None) -> None:
    engine = _engine()
    suffix = uuid4().hex[:8]
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        parent_body = _alert(
            f"p-{suffix}", "parent disk", f"ci-p-{suffix}", severity="critical", minutes_ago=10
        )
        child_body = _alert(
            f"c-{suffix}", "child query", f"ci-c-{suffix}", minutes_ago=8
        )
        parent = _ingest(conn, body=parent_body)
        child = _ingest(conn, body=child_body)
        _edge(conn, parent, child, "CAUSES")
        cleared, inserted = ingest_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor="lab-alpha-agent",
            body={
                **parent_body,
                "status": "cleared",
                "observed_at": datetime.now(UTC).isoformat(),
            },
            idempotency_key=f"idem-{uuid4().hex}",
        )
        assert inserted is False
        assert cleared["id"] == parent["id"]
        assert cleared["status"] == "cleared"
        child_after = get_event(conn, TENANT_ALPHA_ID, UUID(child["id"]))
        assert child_after is not None
        assert child_after["status"] == "open"
        assess_root_cause(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=UUID(child["id"]),
            actor="lab-alpha-agent",
        )
        child_still = get_event(conn, TENANT_ALPHA_ID, UUID(child["id"]))
        assert child_still is not None
        assert child_still["status"] == "open"


def test_incident_closure_does_not_clear_active_event(migrated_database: None) -> None:
    engine = _engine()
    suffix = uuid4().hex[:8]
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        event = _ingest(
            conn,
            body=_alert(f"cl-{suffix}", "still firing", f"ci-cl-{suffix}", severity="critical"),
        )
        group_id = UUID(event["correlation_group_id"])
        incident_id = conn.execute(
            text(
                """
                SELECT incident_id FROM events.correlation_groups
                WHERE tenant_id = :t AND id = :id
                """
            ),
            {"t": TENANT_ALPHA_ID, "id": group_id},
        ).scalar_one()
        assert incident_id is not None
        for target, reason in (
            ("classified", None),
            ("assigned", None),
            ("investigating", None),
            ("resolution_proposed", None),
            ("resolution_in_progress", None),
            ("resolved", "lab restore"),
            ("closed", None),
        ):
            transition_incident(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                incident_id=incident_id,
                actor="lab-alpha-agent",
                target=target,
                reason=reason,
            )
        closed = get_incident(conn, TENANT_ALPHA_ID, incident_id)
        assert closed is not None
        assert closed["state"] == "closed"
        active = get_event(conn, TENANT_ALPHA_ID, UUID(event["id"]))
        assert active is not None
        assert active["status"] == "open"
        links = list_record_links(conn, TENANT_ALPHA_ID, UUID(event["id"]))
        assert any(row["related_type"] == "INCIDENT" and row["status"] == "ACTIVE" for row in links)


def test_itsm_links_problem_and_change_independent_lifecycle(
    migrated_database: None,
) -> None:
    engine = _engine()
    suffix = uuid4().hex[:8]
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        event = _ingest(
            conn,
            body=_alert(f"lk-{suffix}", "linked event", f"ci-lk-{suffix}"),
        )
        problem = create_problem(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor="lab-alpha-agent",
            body={"summary": f"lab problem {suffix}"},
            idempotency_key=f"prb-{suffix}",
        )
        change = create_change(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor="lab-alpha-agent",
            body={
                "summary": f"lab change {suffix}",
                "change_type": "standard",
                "change_model": "lab-standard",
                "risk": "low",
                "impact": "low",
                "urgency": "low",
            },
            idempotency_key=f"chg-{suffix}",
        )
        upsert_record_link(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor="lab-alpha-agent",
            body={
                "event_id": event["id"],
                "related_type": "PROBLEM",
                "related_id": problem["id"],
                "relationship_type": "EVIDENCE_FOR",
            },
        )
        upsert_record_link(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor="lab-alpha-agent",
            body={
                "event_id": event["id"],
                "related_type": "CHANGE",
                "related_id": change["id"],
                "relationship_type": "RELATED_CHANGE",
            },
        )
        links = list_record_links(conn, TENANT_ALPHA_ID, UUID(event["id"]))
        types = {row["related_type"] for row in links}
        assert "PROBLEM" in types
        assert "CHANGE" in types
        refreshed = get_event(conn, TENANT_ALPHA_ID, UUID(event["id"]))
        assert refreshed is not None
        assert refreshed["status"] == "open"
        assert "state" not in refreshed


def test_beta_cannot_read_alpha_rca_or_links(migrated_database: None) -> None:
    engine = _engine()
    suffix = uuid4().hex[:8]
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        event = _ingest(
            conn,
            body=_alert(f"iso-{suffix}", "alpha only", f"ci-iso-{suffix}"),
        )
        assessment = assess_root_cause(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=UUID(event["id"]),
            actor="lab-alpha-agent",
        )
        assessment_id = assessment["id"]

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as app_conn:
        set_tenant_guc_psycopg(app_conn, TENANT_BETA_ID)
        beta_rca = app_conn.execute(
            "SELECT count(*) FROM intelligence.root_cause_assessments WHERE id = %s",
            [assessment_id],
        ).fetchone()
        assert beta_rca is not None
        assert beta_rca[0] == 0
        beta_links = app_conn.execute(
            "SELECT count(*) FROM events.record_links WHERE event_id = %s",
            [event["id"]],
        ).fetchone()
        assert beta_links is not None
        assert beta_links[0] == 0
        set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
        alpha_rca = app_conn.execute(
            "SELECT count(*) FROM intelligence.root_cause_assessments WHERE id = %s",
            [assessment_id],
        ).fetchone()
        assert alpha_rca is not None
        assert alpha_rca[0] == 1


def test_openapi_unchanged_and_no_rca_route(migrated_database: None) -> None:
    spec = load_openapi()
    assert spec["info"]["version"] == "0.9.0-phase9"
    paths = spec.get("paths") or {}
    assert not any("/root-cause" in path for path in paths)
    assert not any("record-link" in path for path in paths)
