"""OI isolation helpers: redaction, cache keys, export, outbox loop/retry."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.modules.ai.types import redact
from itsm_api.modules.intelligence.common import IntelligenceValidationError, dump_row
from itsm_api.modules.intelligence.flags import require_oi_enabled
from itsm_api.modules.outbox.service import enqueue
from itsm_api.tenancy import cache_key, set_tenant_guc

MAX_OUTBOX_ATTEMPTS = 8
OI_NOTIFICATION_TYPES = frozenset(
    {
        "event.intelligence_completed",
        "intelligence.assessment.created",
        "event.relationship_proposed",
        "knowledge.definition_proposed",
        "remediation.requested",
    }
)
# A consumer of the key must not enqueue any type in the value (loop prevention).
LOOP_BLOCKED: dict[str, frozenset[str]] = {
    "event.intelligence_completed": frozenset(
        {"event.intelligence_completed", "intelligence.assessment.created"}
    ),
    "intelligence.assessment.created": frozenset(
        {"event.intelligence_completed", "intelligence.assessment.created"}
    ),
    "event.relationship_proposed": frozenset({"event.relationship_proposed"}),
    "knowledge.definition_proposed": frozenset({"knowledge.definition_proposed"}),
    "remediation.requested": frozenset({"remediation.requested"}),
}

OI_TABLES = (
    "intelligence.definitions",
    "intelligence.definition_revisions",
    "intelligence.assessments",
    "intelligence.agent_schedules",
    "intelligence.agent_runs",
    "intelligence.knowledge_proposals",
    "intelligence.remediation_suggestions",
    "events.relationships",
)


def redact_event_text(value: Any) -> Any:
    """Strip credentials/tokens before indexing, scoring, or mock-LLM prompts."""
    return redact(value)


def oi_cache_key(tenant_id: UUID | None, kind: str, ident: str) -> str:
    """Valkey is not deployed; keys stay tenant-prefixed for when it lands."""
    suffix = f"oi:{kind}:{ident}"
    return cache_key(tenant_id, suffix)


def should_retry_outbox(*, attempt: int, published: bool) -> bool:
    if published:
        return False
    return 1 <= attempt <= MAX_OUTBOX_ATTEMPTS


def assert_no_oi_feedback_loop(consumed_type: str | None, enqueue_type: str) -> None:
    if not consumed_type:
        return
    blocked = LOOP_BLOCKED.get(consumed_type, frozenset())
    if enqueue_type in blocked:
        raise IntelligenceValidationError(
            f"outbox loop prevented: {consumed_type} must not enqueue {enqueue_type}",
            code="feedback_loop",
        )


def enqueue_oi_notification(
    connection: Connection,
    *,
    tenant_id: UUID,
    event_type: str,
    event_id: UUID | None = None,
    payload: dict[str, Any] | None = None,
    aggregate_id: UUID | str | None = None,
    consumed_type: str | None = None,
) -> UUID:
    require_oi_enabled()
    if event_type not in OI_NOTIFICATION_TYPES:
        raise IntelligenceValidationError(
            f"unknown OI notification type {event_type}",
            code="invalid_event_type",
        )
    assert_no_oi_feedback_loop(consumed_type, event_type)
    body = redact_event_text(payload or {})
    if not isinstance(body, dict):
        body = {"value": body}
    return enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=event_type,
        event_id=event_id,
        payload=body,
        aggregate_id=aggregate_id or event_id,
    )


def search_definitions(
    connection: Connection,
    tenant_id: UUID,
    query: str,
    *,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Lexical search over unpublished definitions. Tenant from GUC only."""
    require_oi_enabled()
    set_tenant_guc(connection, tenant_id)
    needle = (query or "").strip()
    if not needle:
        return []
    like = f"%{needle.lower()}%"
    rows = connection.execute(
        text(
            """
            SELECT d.id, d.display_id, d.product_label, d.family, d.lifecycle,
                   r.error_code, r.message_pattern, r.auto_remediation
            FROM intelligence.definitions d
            JOIN intelligence.definition_revisions r
              ON r.tenant_id = d.tenant_id AND r.id = d.current_revision_id
            WHERE d.tenant_id = :tenant_id
              AND (
                    lower(d.product_label) LIKE :like
                 OR lower(r.error_code) LIKE :like
                 OR lower(r.message_pattern) LIKE :like
                 OR lower(d.display_id) LIKE :like
              )
            ORDER BY d.display_id
            LIMIT :limit
            """
        ),
        {"tenant_id": tenant_id, "like": like, "limit": min(max(limit, 1), 200)},
    ).mappings()
    return [dump_row(row) for row in rows]


def export_intelligence(
    connection: Connection,
    tenant_id: UUID,
) -> dict[str, Any]:
    """Tenant-scoped lab export. Secrets redacted. Not a production extract."""
    require_oi_enabled()
    set_tenant_guc(connection, tenant_id)
    assessments = [
        dump_row(row)
        for row in connection.execute(
            text(
                """
                SELECT id, display_id, event_id, decision, identification_score,
                       llm_status, auto_remediation, created_at
                FROM intelligence.assessments
                WHERE tenant_id = :tenant_id
                ORDER BY created_at ASC, display_id ASC
                LIMIT 500
                """
            ),
            {"tenant_id": tenant_id},
        ).mappings()
    ]
    suggestion_rows = [
        dump_row(row)
        for row in connection.execute(
            text(
                """
                SELECT id, display_id, event_id, status, auto_remediation,
                       high_confidence, executable
                FROM intelligence.remediation_suggestions
                WHERE tenant_id = :tenant_id
                ORDER BY display_id ASC
                LIMIT 500
                """
            ),
            {"tenant_id": tenant_id},
        ).mappings()
    ]
    relationship_count = connection.execute(
        text(
            """
            SELECT count(*) FROM events.relationships
            WHERE tenant_id = :tenant_id
            """
        ),
        {"tenant_id": tenant_id},
    ).scalar_one()
    definition_count = connection.execute(
        text(
            """
            SELECT count(*) FROM intelligence.definitions
            WHERE tenant_id = :tenant_id
            """
        ),
        {"tenant_id": tenant_id},
    ).scalar_one()
    return {
        "tenant_id": str(tenant_id),
        "assessments": redact_event_text(assessments),
        "suggestions": redact_event_text(suggestion_rows),
        "relationship_count": int(relationship_count or 0),
        "definition_count": int(definition_count or 0),
        "redacted": True,
        "live_execute": False,
        "live_llm": False,
        "gpu": False,
    }
