"""Event-to-event graph: many-to-many, inverses, cycles, RLS. No Execute."""

from __future__ import annotations

import os
from uuid import UUID, uuid4

import psycopg
import pytest
from sqlalchemy import create_engine, text
from tests.conftest import sqlalchemy_to_psycopg

from itsm_api.errors import load_openapi
from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.modules.events.graph import (
    GraphValidationError,
    add_graph_group_member,
    create_graph_group,
    create_relationship,
    graph_for_event,
    list_graph_groups_for_event,
    list_relationship_views,
    traverse_neighborhood,
)
from itsm_api.modules.events.service import ingest_event
from itsm_api.tenancy import set_tenant_guc, set_tenant_guc_psycopg

pytestmark = pytest.mark.integration


def _engine():
    return create_engine(os.environ["DATABASE_URL"])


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


def _alert(external_id: str, summary: str) -> dict:
    return {
        "source": "synthetic_lab",
        "external_id": external_id,
        "event_class": "alert",
        "severity": "warning",
        "summary": summary,
        "resource": {"identity": f"ci-{external_id}"},
    }


def _rel(conn, source: dict, target: dict, relationship_type: str, **extra: object) -> dict:
    return create_relationship(
        conn,
        tenant_id=TENANT_ALPHA_ID,
        actor="lab-alpha-agent",
        body={
            "source_event_id": source["id"],
            "target_event_id": target["id"],
            "relationship_type": relationship_type,
            "status": "ACTIVE",
            "creation_method": "MANUAL",
            **extra,
        },
    )


def test_many_to_many_typed_edges_and_derived_inverses(migrated_database: None) -> None:
    engine = _engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        parent = _ingest(
            conn, tenant_id=TENANT_ALPHA_ID, body=_alert(f"p-{uuid4().hex[:8]}", "parent")
        )
        child = _ingest(
            conn, tenant_id=TENANT_ALPHA_ID, body=_alert(f"c-{uuid4().hex[:8]}", "child")
        )
        peer = _ingest(
            conn, tenant_id=TENANT_ALPHA_ID, body=_alert(f"k-{uuid4().hex[:8]}", "peer")
        )
        first = _rel(conn, parent, child, "PARENT_OF")
        second = _rel(conn, parent, peer, "CAUSES")
        third = _rel(conn, child, peer, "CORRELATED_WITH")
        created_ids = {first["id"], second["id"], third["id"]}
        assert len(created_ids) == 3
        parent_views = list_relationship_views(conn, TENANT_ALPHA_ID, UUID(parent["id"]))
        assert {row["relationship_type"] for row in parent_views} == {"PARENT_OF", "CAUSES"}
        assert all(row["derived_inverse"] is False for row in parent_views)
        child_views = list_relationship_views(conn, TENANT_ALPHA_ID, UUID(child["id"]))
        inverses = [row for row in child_views if row["relationship_type"] == "PARENT_OF"]
        assert len(inverses) == 1
        assert inverses[0]["view_type"] == "CHILD_OF"
        assert inverses[0]["derived_inverse"] is True
        stored = conn.execute(
            text(
                """
                SELECT id FROM events.relationships
                WHERE tenant_id = :t AND id = ANY(CAST(:ids AS uuid[]))
                """
            ),
            {"t": TENANT_ALPHA_ID, "ids": list(created_ids)},
        ).fetchall()
        assert {str(row.id) for row in stored} == created_ids
        revisions = conn.execute(
            text(
                """
                SELECT count(*) FROM events.relationship_revisions
                WHERE tenant_id = :t AND relationship_id = ANY(CAST(:ids AS uuid[]))
                """
            ),
            {"t": TENANT_ALPHA_ID, "ids": list(created_ids)},
        ).scalar_one()
        assert int(revisions) == 3
        parent_cols = conn.execute(
            text(
                """
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = 'events' AND table_name = 'normalized'
                  AND column_name IN ('parent_id', 'parent_event_id', 'root_event_id')
                """
            )
        ).fetchall()
        assert parent_cols == []


def test_self_edge_and_duplicate_live_edge_rejected(migrated_database: None) -> None:
    engine = _engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        event = _ingest(
            conn, tenant_id=TENANT_ALPHA_ID, body=_alert(f"s-{uuid4().hex[:8]}", "self")
        )
        other = _ingest(
            conn, tenant_id=TENANT_ALPHA_ID, body=_alert(f"o-{uuid4().hex[:8]}", "other")
        )
        with pytest.raises(GraphValidationError) as exc:
            _rel(conn, event, event, "CAUSES")
        assert exc.value.code == "self_edge"
        _rel(conn, event, other, "CAUSES")
        with pytest.raises(GraphValidationError) as dup:
            _rel(conn, event, other, "CAUSES")
        assert dup.value.code == "duplicate_live_edge"


def test_cross_tenant_edge_rejected(migrated_database: None) -> None:
    engine = _engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        alpha = _ingest(
            conn, tenant_id=TENANT_ALPHA_ID, body=_alert(f"a-{uuid4().hex[:8]}", "alpha")
        )
        set_tenant_guc(conn, TENANT_BETA_ID)
        beta = _ingest(conn, tenant_id=TENANT_BETA_ID, body=_alert(f"b-{uuid4().hex[:8]}", "beta"))
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        with pytest.raises(GraphValidationError) as exc:
            create_relationship(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor="lab-alpha-agent",
                body={
                    "source_event_id": alpha["id"],
                    "target_event_id": beta["id"],
                    "relationship_type": "CAUSES",
                },
            )
        assert exc.value.code == "event_not_found"


def test_causal_cycle_rejected_correlation_cycle_allowed(migrated_database: None) -> None:
    engine = _engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        one = _ingest(conn, tenant_id=TENANT_ALPHA_ID, body=_alert(f"1-{uuid4().hex[:8]}", "one"))
        two = _ingest(conn, tenant_id=TENANT_ALPHA_ID, body=_alert(f"2-{uuid4().hex[:8]}", "two"))
        three = _ingest(
            conn, tenant_id=TENANT_ALPHA_ID, body=_alert(f"3-{uuid4().hex[:8]}", "three")
        )
        _rel(conn, one, two, "CAUSES")
        _rel(conn, two, three, "CAUSES")
        with pytest.raises(GraphValidationError) as exc:
            _rel(conn, three, one, "CAUSES")
        assert exc.value.code == "causal_cycle"
        _rel(conn, one, two, "CORRELATED_WITH")
        _rel(conn, two, three, "CORRELATED_WITH")
        loop = _rel(conn, three, one, "CORRELATED_WITH")
        assert loop["relationship_type"] == "CORRELATED_WITH"


def test_bounded_traversal_and_multi_group_membership(migrated_database: None) -> None:
    engine = _engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        chain = [
            _ingest(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                body=_alert(f"n{index}-{uuid4().hex[:8]}", f"node-{index}"),
            )
            for index in range(7)
        ]
        for index in range(6):
            _rel(conn, chain[index], chain[index + 1], "PARENT_OF")
        neighborhood = traverse_neighborhood(
            conn, TENANT_ALPHA_ID, UUID(chain[0]["id"]), max_depth=4
        )
        ids = {node["id"] for node in neighborhood["nodes"]}
        assert chain[0]["id"] in ids
        assert chain[4]["id"] in ids
        assert chain[5]["id"] not in ids
        assert chain[6]["id"] not in ids
        assert neighborhood["truncated"] is True
        assert neighborhood["max_depth"] == 4
        group_a = create_graph_group(
            conn, tenant_id=TENANT_ALPHA_ID, actor="lab-alpha-agent", body={"label": "group-a"}
        )
        group_b = create_graph_group(
            conn, tenant_id=TENANT_ALPHA_ID, actor="lab-alpha-agent", body={"label": "group-b"}
        )
        add_graph_group_member(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            group_id=UUID(group_a["id"]),
            event_id=UUID(chain[0]["id"]),
            actor="lab-alpha-agent",
        )
        add_graph_group_member(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            group_id=UUID(group_b["id"]),
            event_id=UUID(chain[0]["id"]),
            actor="lab-alpha-agent",
        )
        groups = list_graph_groups_for_event(conn, TENANT_ALPHA_ID, UUID(chain[0]["id"]))
        assert {row["id"] for row in groups} == {group_a["id"], group_b["id"]}
        payload = graph_for_event(conn, TENANT_ALPHA_ID, UUID(chain[0]["id"]))
        assert len(payload["correlation_groups"]) >= 2
        assessments = conn.execute(
            text(
                "SELECT count(*) FROM intelligence.assessments WHERE event_id = :id"
            ),
            {"id": chain[0]["id"]},
        ).scalar_one()
        assert int(assessments) == 0


def test_beta_cannot_read_alpha_edges(migrated_database: None) -> None:
    engine = _engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        source = _ingest(conn, tenant_id=TENANT_ALPHA_ID, body=_alert(f"x-{uuid4().hex[:8]}", "x"))
        target = _ingest(conn, tenant_id=TENANT_ALPHA_ID, body=_alert(f"y-{uuid4().hex[:8]}", "y"))
        edge = _rel(conn, source, target, "DEPENDS_ON")
        edge_id = edge["id"]

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as app_conn:
        set_tenant_guc_psycopg(app_conn, TENANT_BETA_ID)
        beta = app_conn.execute(
            "SELECT count(*) FROM events.relationships WHERE id = %s",
            [edge_id],
        ).fetchone()
        assert beta is not None
        assert beta[0] == 0
        set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
        alpha = app_conn.execute(
            "SELECT count(*) FROM events.relationships WHERE id = %s",
            [edge_id],
        ).fetchone()
        assert alpha is not None
        assert alpha[0] == 1


def test_openapi_unchanged_and_no_graph_route(migrated_database: None) -> None:
    spec = load_openapi()
    assert spec["info"]["version"] == "0.9.0-phase9"
    paths = spec.get("paths") or {}
    assert not any("/events/" in path and "relationship" in path for path in paths)
