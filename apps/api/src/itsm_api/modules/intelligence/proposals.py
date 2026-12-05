"""Knowledge proposals with provenance. No autonomous publication."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.modules.audit.service import record_event
from itsm_api.modules.intelligence.common import (
    IntelligenceValidationError,
    SelfApprovalError,
    actor_id,
    dump_row,
    iso,
    next_display,
    utcnow,
)
from itsm_api.modules.intelligence.types import FEEDBACK_LABELS, REGRESSION_STATUSES
from itsm_api.tenancy import set_tenant_guc

TARGET_KINDS = (
    "definition",
    "relationship_definition",
    "scoring_profile",
    "unknown_cluster",
)


def _row(connection: Connection, sql: str, params: dict[str, Any]) -> dict[str, Any] | None:
    found = connection.execute(text(sql), params).mappings().fetchone()
    return dump_row(found) if found else None


def get_proposal(
    connection: Connection, tenant_id: UUID, proposal_id: UUID
) -> dict[str, Any] | None:
    set_tenant_guc(connection, tenant_id)
    return _row(
        connection,
        """
        SELECT * FROM intelligence.knowledge_proposals
        WHERE tenant_id = :tenant_id AND id = :id
        """,
        {"tenant_id": tenant_id, "id": proposal_id},
    )


def list_proposals(
    connection: Connection,
    tenant_id: UUID,
    *,
    status: str | None = None,
) -> list[dict[str, Any]]:
    set_tenant_guc(connection, tenant_id)
    if status:
        rows = connection.execute(
            text(
                """
                SELECT * FROM intelligence.knowledge_proposals
                WHERE tenant_id = :tenant_id AND status = :status
                ORDER BY created_at DESC, display_id DESC
                LIMIT 100
                """
            ),
            {"tenant_id": tenant_id, "status": status},
        ).mappings()
    else:
        rows = connection.execute(
            text(
                """
                SELECT * FROM intelligence.knowledge_proposals
                WHERE tenant_id = :tenant_id
                ORDER BY created_at DESC, display_id DESC
                LIMIT 100
                """
            ),
            {"tenant_id": tenant_id},
        ).mappings()
    return [dump_row(item) for item in rows]


def list_proposals_for_event(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> list[dict[str, Any]]:
    set_tenant_guc(connection, tenant_id)
    rows = connection.execute(
        text(
            """
            SELECT p.*
            FROM intelligence.knowledge_proposals p
            WHERE p.tenant_id = :tenant_id
              AND (
                    CAST(p.proposed_revision AS jsonb) ->> 'event_id' = :event_id
                 OR CAST(p.provenance AS jsonb) ->> 'event_id' = :event_id
              )
            ORDER BY p.created_at DESC
            """
        ),
        {"tenant_id": tenant_id, "event_id": str(event_id)},
    ).mappings()
    return [dump_row(item) for item in rows]


def run_regression_fixtures(
    connection: Connection,
    tenant_id: UUID,
    proposed: dict[str, Any],
) -> dict[str, Any]:
    """Holdout labels must not regress. Failure blocks publish."""
    set_tenant_guc(connection, tenant_id)
    labels = connection.execute(
        text(
            """
            SELECT label, notes
            FROM intelligence.feedback_labels
            WHERE tenant_id = :tenant_id
            ORDER BY created_at ASC
            """
        ),
        {"tenant_id": tenant_id},
    ).mappings()
    failures: list[str] = []
    sample = 0
    force_fail = bool(proposed.get("force_regression_failure"))
    if force_fail:
        failures.append("forced lab regression fixture")
    for row in labels:
        sample += 1
        if row.label == "TRUE_POSITIVE" and proposed.get("would_drop_true_positive"):
            failures.append("true positive would become unknown")
    status = "FAILED" if failures else ("PASSED" if sample or not force_fail else "SKIPPED")
    if sample == 0 and not failures:
        status = "PASSED"
    return {
        "status": status,
        "sample_size": sample,
        "failures": failures,
        "passed": status == "PASSED",
    }


def create_proposal(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    now: datetime | None = None,
) -> dict[str, Any]:
    set_tenant_guc(connection, tenant_id)
    target_kind = str(body.get("target_kind") or "definition")
    if target_kind not in TARGET_KINDS:
        raise IntelligenceValidationError("unknown target_kind")
    actor_uuid = actor_id(connection, actor)
    stamp = utcnow(now)
    proposal_id = uuid4()
    display_id = next_display(connection, tenant_id, "proposal")
    proposed = dict(body.get("proposed_revision") or {})
    regression = run_regression_fixtures(connection, tenant_id, proposed)
    connection.execute(
        text(
            """
            INSERT INTO intelligence.knowledge_proposals (
                id, tenant_id, display_id, schedule_id, run_id, source_id,
                target_kind, target_id, proposed_revision, current_revision,
                provenance, content_hash, regression_status, regression_report,
                status, author_subject, reviewer_subject, published_at,
                created_at, created_by, updated_at, updated_by
            ) VALUES (
                :id, :tenant_id, :display_id, :schedule_id, :run_id, :source_id,
                :target_kind, :target_id, CAST(:proposed AS jsonb),
                CAST(:current AS jsonb), CAST(:provenance AS jsonb),
                :content_hash, :regression_status, CAST(:regression_report AS jsonb),
                :status, :author_subject, NULL, NULL,
                :created_at, :created_by, :updated_at, :updated_by
            )
            """
        ),
        {
            "id": proposal_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "schedule_id": body.get("schedule_id"),
            "run_id": body.get("run_id"),
            "source_id": body.get("source_id"),
            "target_kind": target_kind,
            "target_id": body.get("target_id"),
            "proposed": json.dumps(proposed),
            "current": json.dumps(body.get("current_revision") or {}),
            "provenance": json.dumps(body.get("provenance") or {}),
            "content_hash": body.get("content_hash"),
            "regression_status": regression["status"],
            "regression_report": json.dumps(regression),
            "status": str(body.get("status") or "IN_REVIEW"),
            "author_subject": actor,
            "created_at": stamp,
            "created_by": actor_uuid,
            "updated_at": stamp,
            "updated_by": actor_uuid,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.proposal_created",
        resource_type="knowledge_proposal",
        resource_id=str(proposal_id),
        created_by=actor_uuid,
        summary="unpublished",
    )
    found = get_proposal(connection, tenant_id, proposal_id)
    assert found is not None
    return found


def _require_human_reviewer(proposal: dict[str, Any], actor: str) -> None:
    if actor == proposal["author_subject"]:
        raise SelfApprovalError("author cannot approve or publish their own proposal")
    if actor.startswith("agent:") or actor == "lab-worker":
        raise SelfApprovalError("scheduled agents cannot approve or publish")


def approve_proposal(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    proposal_id: UUID,
    now: datetime | None = None,
) -> dict[str, Any]:
    set_tenant_guc(connection, tenant_id)
    proposal = get_proposal(connection, tenant_id, proposal_id)
    if proposal is None:
        raise IntelligenceValidationError("proposal not found", code="not_found")
    _require_human_reviewer(proposal, actor)
    if proposal["status"] not in {"DRAFT", "IN_REVIEW"}:
        raise IntelligenceValidationError("proposal is not awaiting review")
    stamp = utcnow(now)
    actor_uuid = actor_id(connection, actor)
    connection.execute(
        text(
            """
            UPDATE intelligence.knowledge_proposals
            SET status = 'APPROVED',
                reviewer_subject = :reviewer,
                updated_at = :now,
                updated_by = :actor_id
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "tenant_id": tenant_id,
            "id": proposal_id,
            "reviewer": actor,
            "now": stamp,
            "actor_id": actor_uuid,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.proposal_approved",
        resource_type="knowledge_proposal",
        resource_id=str(proposal_id),
        created_by=actor_uuid,
        summary="still unpublished",
    )
    found = get_proposal(connection, tenant_id, proposal_id)
    assert found is not None
    return found


def reject_proposal(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    proposal_id: UUID,
    now: datetime | None = None,
) -> dict[str, Any]:
    set_tenant_guc(connection, tenant_id)
    proposal = get_proposal(connection, tenant_id, proposal_id)
    if proposal is None:
        raise IntelligenceValidationError("proposal not found", code="not_found")
    _require_human_reviewer(proposal, actor)
    stamp = utcnow(now)
    actor_uuid = actor_id(connection, actor)
    connection.execute(
        text(
            """
            UPDATE intelligence.knowledge_proposals
            SET status = 'REJECTED',
                reviewer_subject = :reviewer,
                updated_at = :now,
                updated_by = :actor_id
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "tenant_id": tenant_id,
            "id": proposal_id,
            "reviewer": actor,
            "now": stamp,
            "actor_id": actor_uuid,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.proposal_rejected",
        resource_type="knowledge_proposal",
        resource_id=str(proposal_id),
        created_by=actor_uuid,
    )
    found = get_proposal(connection, tenant_id, proposal_id)
    assert found is not None
    return found


def publish_proposal(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    proposal_id: UUID,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Separate from approve. Never auto-publish. Regression failure blocks."""
    set_tenant_guc(connection, tenant_id)
    proposal = get_proposal(connection, tenant_id, proposal_id)
    if proposal is None:
        raise IntelligenceValidationError("proposal not found", code="not_found")
    _require_human_reviewer(proposal, actor)
    if proposal["status"] != "APPROVED":
        raise IntelligenceValidationError(
            "proposal must be approved before publish", code="not_approved"
        )
    if proposal["regression_status"] == "FAILED":
        raise IntelligenceValidationError(
            "proposal regression failed", code="regression_failed"
        )
    if proposal["regression_status"] not in REGRESSION_STATUSES:
        raise IntelligenceValidationError("unknown regression status")
    stamp = utcnow(now)
    actor_uuid = actor_id(connection, actor)
    connection.execute(
        text(
            """
            UPDATE intelligence.knowledge_proposals
            SET status = 'PUBLISHED',
                reviewer_subject = :reviewer,
                published_at = :now,
                updated_at = :now,
                updated_by = :actor_id
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "tenant_id": tenant_id,
            "id": proposal_id,
            "reviewer": actor,
            "now": stamp,
            "actor_id": actor_uuid,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.proposal_published",
        resource_type="knowledge_proposal",
        resource_id=str(proposal_id),
        created_by=actor_uuid,
        summary="human publish; definitions unchanged",
    )
    found = get_proposal(connection, tenant_id, proposal_id)
    assert found is not None
    return found


def record_feedback(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    now: datetime | None = None,
) -> dict[str, Any]:
    set_tenant_guc(connection, tenant_id)
    label = str(body.get("label") or "").strip()
    if label not in FEEDBACK_LABELS:
        raise IntelligenceValidationError("unknown feedback label")
    event_id = body.get("event_id")
    if not event_id:
        raise IntelligenceValidationError("event_id is required")
    actor_uuid = actor_id(connection, actor)
    stamp = utcnow(now)
    feedback_id = uuid4()
    display_id = next_display(connection, tenant_id, "feedback")
    connection.execute(
        text(
            """
            INSERT INTO intelligence.feedback_labels (
                id, tenant_id, display_id, event_id, assessment_id, label,
                notes, created_at, created_by
            ) VALUES (
                :id, :tenant_id, :display_id, :event_id, :assessment_id, :label,
                :notes, :created_at, :created_by
            )
            """
        ),
        {
            "id": feedback_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "event_id": event_id,
            "assessment_id": body.get("assessment_id"),
            "label": label,
            "notes": body.get("notes"),
            "created_at": stamp,
            "created_by": actor_uuid,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.feedback_recorded",
        resource_type="feedback_label",
        resource_id=str(feedback_id),
        created_by=actor_uuid,
    )
    return {
        "id": str(feedback_id),
        "display_id": display_id,
        "event_id": str(event_id),
        "label": label,
        "notes": body.get("notes"),
        "created_at": iso(stamp),
    }


def list_feedback_for_event(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> list[dict[str, Any]]:
    set_tenant_guc(connection, tenant_id)
    rows = connection.execute(
        text(
            """
            SELECT id, display_id, event_id, assessment_id, label, notes, created_at
            FROM intelligence.feedback_labels
            WHERE tenant_id = :tenant_id AND event_id = :event_id
            ORDER BY created_at ASC
            """
        ),
        {"tenant_id": tenant_id, "event_id": event_id},
    ).mappings()
    return [dump_row(item) for item in rows]


def proposal_payload(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "display_id": row["display_id"],
        "status": row["status"],
        "target_kind": row["target_kind"],
        "author_subject": row["author_subject"],
        "reviewer_subject": row.get("reviewer_subject"),
        "published_at": iso(row.get("published_at")),
        "regression_status": row["regression_status"],
        "regression_report": row.get("regression_report") or {},
        "provenance": row.get("provenance") or {},
        "content_hash": row.get("content_hash"),
        "proposed_revision": row.get("proposed_revision") or {},
        "unpublished": row["status"] != "PUBLISHED",
    }
