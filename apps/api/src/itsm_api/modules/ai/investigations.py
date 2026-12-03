"""Bounded in-process investigations. Tools enforced outside the prompt."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.errors import problem_type
from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.ai.extract import extract_context
from itsm_api.modules.ai.service import create_invocation
from itsm_api.modules.ai.types import MAX_EVIDENCE_IDS, allowed_tools, parse_agent_output
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.incidents.service import get_incident, mark_queued_investigation
from itsm_api.modules.knowledge.service import search_articles
from itsm_api.modules.knowledge.types import KnowledgeValidationError
from itsm_api.modules.outbox.service import enqueue

COMPLETED_TYPE = "investigation.completed"
FAILED_TYPE = "investigation.failed"
ALLOWED_INVESTIGATION_TOOLS = allowed_tools("investigation")

_SELECT = """
    SELECT id, tenant_id, display_id, incident_id, state, extracted_context,
           observations, hypotheses, missing_evidence, citation_revision_ids,
           confidence_limitations, next_steps, invocation_ids, tools_used,
           error_code, error_detail, created_at, updated_at, record_version
    FROM ai.investigations
"""


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _next_id(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO ai.investigation_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = ai.investigation_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"INV-{int(row.last_value):07d}"


def _load(value: Any) -> Any:
    if value is None:
        return []
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        return json.loads(value)
    return value


def _dump(value: Any) -> str:
    return json.dumps(value if value is not None else [])


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def investigation_payload(row: Any) -> dict[str, Any]:
    error = None
    if row.error_code:
        error = {
            "type": problem_type(row.error_code),
            "title": "Investigation failed",
            "status": 503 if row.error_code == "provider_outage" else 422,
            "code": row.error_code,
            "detail": row.error_detail,
        }
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "incident_id": str(row.incident_id),
        "state": row.state,
        "extracted_context": _load(row.extracted_context) or {},
        "observations": _load(row.observations) or [],
        "hypotheses": _load(row.hypotheses) or [],
        "missing_evidence": _load(row.missing_evidence) or [],
        "citation_revision_ids": _load(row.citation_revision_ids) or [],
        "confidence_limitations": row.confidence_limitations,
        "next_steps": _load(row.next_steps) or [],
        "invocation_ids": _load(row.invocation_ids) or [],
        "tools_used": _load(row.tools_used) or [],
        "error": error,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def get_investigation(
    connection: Connection, tenant_id: UUID, investigation_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": investigation_id},
    ).fetchone()
    return investigation_payload(row) if row else None


def get_investigation_for_incident(
    connection: Connection,
    tenant_id: UUID,
    incident_id: UUID,
    investigation_id: UUID,
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            _SELECT + " WHERE tenant_id = :tenant_id AND incident_id = :incident_id AND id = :id"
        ),
        {
            "tenant_id": tenant_id,
            "incident_id": incident_id,
            "id": investigation_id,
        },
    ).fetchone()
    return investigation_payload(row) if row else None


def list_investigations(
    connection: Connection,
    tenant_id: UUID,
    incident_id: UUID,
    *,
    after: UUID | None,
    limit: int,
) -> list[dict[str, Any]]:
    clauses = ["tenant_id = :tenant_id", "incident_id = :incident_id"]
    params: dict[str, Any] = {
        "tenant_id": tenant_id,
        "incident_id": incident_id,
        "limit": limit,
    }
    if after is not None:
        clauses.append("id > :after")
        params["after"] = after
    sql = _SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY id ASC LIMIT :limit"
    return [investigation_payload(row) for row in connection.execute(text(sql), params)]


def find_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            "SELECT investigation_id FROM ai.investigation_idempotency_keys "
            "WHERE tenant_id = :tenant_id AND key = :key"
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_investigation(connection, tenant_id, row.investigation_id)


def _run_search(
    connection: Connection, tenant_id: UUID, context: dict[str, Any]
) -> list[dict[str, Any]]:
    if "search_knowledge" not in ALLOWED_INVESTIGATION_TOOLS:
        return []
    query = " ".join(
        part
        for part in (
            str(context.get("summary") or ""),
            str(context.get("symptoms") or ""),
            " ".join(context.get("keywords") or []),
        )
        if part
    )
    codes = [str(code) for code in (context.get("error_codes") or [])]
    if not query and not codes:
        return []
    try:
        return search_articles(
            connection,
            tenant_id,
            query=query or " ".join(codes),
            error_codes=codes,
            platform=None,
            version=None,
        )
    except KnowledgeValidationError:
        return []


def queue_investigation(
    connection: Connection,
    *,
    tenant_id: UUID,
    incident_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    existing = find_idempotency(connection, tenant_id, idempotency_key)
    if existing is not None:
        return existing
    body = dict(body or {})
    body.pop("tenant_id", None)
    body.pop("tools", None)
    incident = get_incident(connection, tenant_id, incident_id)
    if incident is None:
        raise LookupError("incident not found")
    actor_id = _actor_id(connection, actor)
    investigation_id = uuid4()
    display_id = _next_id(connection, tenant_id)
    connection.execute(
        text(
            """
            INSERT INTO ai.investigations (
                id, tenant_id, display_id, incident_id, state, extracted_context,
                observations, hypotheses, missing_evidence, citation_revision_ids,
                confidence_limitations, next_steps, invocation_ids, tools_used,
                error_code, error_detail,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :incident_id, 'queued', '{}'::jsonb,
                '[]'::jsonb, '[]'::jsonb, '[]'::jsonb, '[]'::jsonb,
                NULL, '[]'::jsonb, '[]'::jsonb, '[]'::jsonb,
                NULL, NULL,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": investigation_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "incident_id": incident_id,
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO ai.investigation_idempotency_keys (
                tenant_id, key, investigation_id, created_at
            )
            VALUES (:tenant_id, :key, :investigation_id, now())
            """
        ),
        {
            "tenant_id": tenant_id,
            "key": idempotency_key,
            "investigation_id": investigation_id,
        },
    )
    mark_queued_investigation(connection, tenant_id, incident_id, actor_id)
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="investigation.queued",
        resource_type="ai.investigations",
        resource_id=str(investigation_id),
        correlation_id=correlation_id,
        summary=f"Queued {display_id}",
        created_by=actor_id,
    )
    return _run_investigation(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        actor_id=actor_id,
        investigation_id=investigation_id,
        incident=incident,
        correlation_id=correlation_id,
    )


def _run_investigation(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    actor_id: UUID,
    investigation_id: UUID,
    incident: dict[str, Any],
    correlation_id: UUID | None,
) -> dict[str, Any]:
    tools_used: list[str] = []
    context: dict[str, Any] = {}
    if "extract_context" in ALLOWED_INVESTIGATION_TOOLS:
        context = extract_context(incident)
        tools_used.append("extract_context")
    observations = [
        f"Incident {incident.get('display_id')} is in state {incident.get('state')}",
    ]
    if context.get("ci"):
        observations.append(f"CI {context['ci']}")
    if context.get("error_codes"):
        observations.append("Error codes " + ", ".join(context["error_codes"]))
    hits: list[dict[str, Any]] = []
    if "search_knowledge" in ALLOWED_INVESTIGATION_TOOLS:
        hits = _run_search(connection, tenant_id, context)
        tools_used.append("search_knowledge")
    citations = [str(hit["revision_id"]) for hit in hits if hit.get("revision_id")]
    if hits:
        observations.append(f"Published knowledge hits: {len(hits)}")
    missing = []
    if not citations:
        missing.append("compatible published knowledge")

    invocation: dict[str, Any] | None = None
    hypotheses: list[str] = []
    next_steps: list[str] = ["Review citations; do not execute"]
    limitations = "Mock investigation; model output is untrusted."
    error_code = None
    error_detail = None
    state = "completed"
    try:
        invocation = create_invocation(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            body={
                "agent": "investigation",
                "input": {
                    "incident_summary": str(
                        context.get("summary") or incident.get("summary") or "incident"
                    ),
                    "symptoms": str(context.get("symptoms") or ""),
                    "error_codes": context.get("error_codes") or [],
                },
                "evidence_ids": citations[:MAX_EVIDENCE_IDS],
            },
            idempotency_key=f"invoc-{investigation_id.hex}",
            correlation_id=correlation_id,
        )
    except Exception as exc:  # noqa: BLE001 — fail closed, do not invent a cause
        state = "failed"
        error_code = "provider_outage"
        error_detail = str(exc)
        limitations = "Provider unavailable; no root cause was inferred."
        hypotheses = []
        next_steps = ["Retry after the gateway recovers"]

    invocation_ids = []
    if invocation is not None:
        invocation_ids.append(invocation["id"])
        status = invocation.get("status")
        parsed = None
        if invocation.get("schema_valid"):
            parsed = parse_agent_output(invocation.get("output"))
        if status == "provider_outage":
            state = "failed"
            error_code = "provider_outage"
            error_detail = invocation.get("error_detail") or "AI gateway unavailable"
            hypotheses = []
            limitations = "Provider outage; model output was discarded."
            next_steps = ["Retry after the gateway recovers"]
        elif status in {"schema_invalid", "budget_exhausted"}:
            state = "failed"
            error_code = str(status)
            error_detail = invocation.get("error_detail")
            hypotheses = []
            limitations = "Model output was not treated as fact."
        elif parsed is not None:
            observations.extend(parsed.observations)
            hypotheses = list(parsed.hypotheses)
            missing.extend(parsed.missing_evidence)
            limitations = parsed.confidence_limitations
            next_steps = list(parsed.next_steps)
            # Model citations are untrusted; only search_knowledge revision IDs count.

    connection.execute(
        text(
            """
            UPDATE ai.investigations SET
                state = :state,
                extracted_context = CAST(:extracted_context AS jsonb),
                observations = CAST(:observations AS jsonb),
                hypotheses = CAST(:hypotheses AS jsonb),
                missing_evidence = CAST(:missing_evidence AS jsonb),
                citation_revision_ids = CAST(:citation_revision_ids AS jsonb),
                confidence_limitations = :confidence_limitations,
                next_steps = CAST(:next_steps AS jsonb),
                invocation_ids = CAST(:invocation_ids AS jsonb),
                tools_used = CAST(:tools_used AS jsonb),
                error_code = :error_code,
                error_detail = :error_detail,
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "state": state,
            "extracted_context": _dump(context),
            "observations": _dump(observations),
            "hypotheses": _dump(hypotheses),
            "missing_evidence": _dump(sorted(set(missing))),
            "citation_revision_ids": _dump(citations),
            "confidence_limitations": limitations,
            "next_steps": _dump(next_steps),
            "invocation_ids": _dump(invocation_ids),
            "tools_used": _dump(tools_used),
            "error_code": error_code,
            "error_detail": error_detail,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": investigation_id,
        },
    )
    event_type = COMPLETED_TYPE if state == "completed" else FAILED_TYPE
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action=event_type,
        resource_type="ai.investigations",
        resource_id=str(investigation_id),
        correlation_id=correlation_id,
        summary=f"{state} investigation {investigation_id}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=event_type,
        aggregate_id=investigation_id,
        correlation_id=correlation_id,
        payload={
            "incident_id": incident["id"],
            "state": state,
            "citation_count": len(citations),
        },
        created_by=actor_id,
    )
    created = get_investigation(connection, tenant_id, investigation_id)
    assert created is not None
    return created
