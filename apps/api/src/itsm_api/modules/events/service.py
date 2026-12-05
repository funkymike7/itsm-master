"""Event ingest writes share a transaction with audit and outbox."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.events.adapter import adapt_event_body
from itsm_api.modules.events.correlate import apply_correlation
from itsm_api.modules.events.enrich import ensure_incident_for_event
from itsm_api.modules.events.operator import (
    EventVersionConflict,
    plan_operator_action,
    preserve_operator,
)
from itsm_api.modules.events.types import (
    MAX_BATCH,
    SEVERITIES,
    STATUSES,
    EventValidationError,
    fingerprint,
    incoming_wins,
    payload_digest,
)
from itsm_api.modules.outbox.service import enqueue

RECEIVED_TYPE = "event.received"

_EVT_SELECT = """
    SELECT n.id, n.tenant_id, n.display_id, n.raw_id, n.source, n.external_id,
           n.event_class, n.severity, n.status, n.summary, n.resource, n.labels,
           n.metrics, n.fingerprint, n.condition_fingerprint, n.episode_id,
           n.extensions, n.observed_at, n.received_at,
           n.occurrence_count, n.last_seen, n.correlation_group_id,
           n.suppressed, n.maintenance_window_id,
           n.created_at, n.updated_at, n.record_version,
           r.digest
    FROM events.normalized n
    JOIN events.raw r ON r.tenant_id = n.tenant_id AND r.id = n.raw_id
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
            INSERT INTO events.display_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = events.display_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"EVT-{int(row.last_value):07d}"


def _dump(value: Any) -> str:
    return json.dumps(value if value is not None else {})


def _load(value: Any) -> Any:
    if value is None:
        return {}
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        return json.loads(value)
    return value


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _parse_observed(raw: Any) -> datetime:
    if raw is None or raw == "":
        return datetime.now(UTC)
    text_value = str(raw).strip()
    if text_value.endswith("Z"):
        text_value = text_value[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text_value)
    except ValueError as exc:
        raise EventValidationError("observed_at must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def event_payload(row: Any, *, include_raw: bool = False) -> dict[str, Any]:
    payload = {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "raw_id": str(row.raw_id),
        "source": row.source,
        "external_id": row.external_id,
        "event_class": row.event_class,
        "severity": row.severity,
        "status": row.status,
        "summary": row.summary,
        "resource": _load(row.resource),
        "labels": _load(row.labels),
        "metrics": _load(row.metrics),
        "fingerprint": row.fingerprint,
        "condition_fingerprint": getattr(row, "condition_fingerprint", None),
        "episode_id": str(row.episode_id) if getattr(row, "episode_id", None) else None,
        "extensions": _load(getattr(row, "extensions", None)),
        "digest": row.digest,
        "observed_at": _iso(row.observed_at),
        "received_at": _iso(row.received_at),
        "occurrence_count": int(row.occurrence_count),
        "last_seen": _iso(row.last_seen),
        "correlation_group_id": str(row.correlation_group_id)
        if getattr(row, "correlation_group_id", None)
        else None,
        "suppressed": bool(getattr(row, "suppressed", False)),
        "maintenance_window_id": str(row.maintenance_window_id)
        if getattr(row, "maintenance_window_id", None)
        else None,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }
    if include_raw and hasattr(row, "raw_payload"):
        payload["raw"] = _load(row.raw_payload)
    return payload


def get_event(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            _EVT_SELECT.replace("r.digest", "r.digest, r.payload AS raw_payload")
            + " WHERE n.tenant_id = :tenant_id AND n.id = :id"
        ),
        {"tenant_id": tenant_id, "id": event_id},
    ).fetchone()
    return event_payload(row, include_raw=True) if row else None


def list_events(
    connection: Connection, tenant_id: UUID, *, after: UUID | None, limit: int
) -> list[Any]:
    clauses = ["n.tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if after is not None:
        clauses.append("n.id > :after")
        params["after"] = after
    sql = (
        _EVT_SELECT
        + " WHERE "
        + " AND ".join(clauses)
        + " ORDER BY n.id ASC LIMIT :limit"
    )
    return list(connection.execute(text(sql), params).fetchall())


def find_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> list[dict[str, Any]] | None:
    row = connection.execute(
        text(
            "SELECT event_ids FROM events.idempotency_keys "
            "WHERE tenant_id = :tenant_id AND key = :key"
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    ids = _load(row.event_ids)
    payloads: list[dict[str, Any]] = []
    for raw_id in ids:
        payload = get_event(connection, tenant_id, UUID(str(raw_id)))
        if payload is not None:
            payloads.append(payload)
    return payloads


def _validate_body(body: dict[str, Any]) -> dict[str, Any]:
    original = dict(body)
    original.pop("tenant_id", None)
    adapted = adapt_event_body(original)
    source = str(adapted.get("source") or "").strip()
    external_id = str(adapted.get("external_id") or "").strip()
    event_class = str(adapted.get("event_class") or "").strip()
    summary = str(adapted.get("summary") or "").strip()
    if not source:
        raise EventValidationError("source is required")
    if not external_id:
        raise EventValidationError("external_id is required")
    if not event_class:
        raise EventValidationError("event_class is required")
    if not summary:
        raise EventValidationError("summary is required")
    severity = str(adapted.get("severity") or "").strip().lower()
    if severity not in SEVERITIES:
        raise EventValidationError(f"severity must be one of {', '.join(SEVERITIES)}")
    status = str(adapted.get("status") or "open").strip().lower()
    if status not in STATUSES:
        raise EventValidationError(f"status must be one of {', '.join(STATUSES)}")
    resource = adapted.get("resource") if isinstance(adapted.get("resource"), dict) else {}
    labels = adapted.get("labels") if isinstance(adapted.get("labels"), dict) else {}
    metrics = adapted.get("metrics") if isinstance(adapted.get("metrics"), dict) else {}
    extensions = (
        adapted.get("extensions") if isinstance(adapted.get("extensions"), dict) else {}
    )
    raw = adapted.get("raw") if isinstance(adapted.get("raw"), dict) else original
    return {
        "source": source,
        "external_id": external_id,
        "event_class": event_class,
        "summary": summary,
        "severity": severity,
        "status": status,
        "resource": resource,
        "labels": labels,
        "metrics": metrics,
        "observed_at": _parse_observed(adapted.get("observed_at")),
        "extensions": extensions,
        "episode_id": adapted.get("episode_id"),
        "condition_fingerprint": adapted.get("condition_fingerprint") or None,
        "raw": raw,
    }


def _find_by_fingerprint(
    connection: Connection, tenant_id: UUID, source: str, print_value: str
) -> Any | None:
    return connection.execute(
        text(
            _EVT_SELECT
            + " WHERE n.tenant_id = :tenant_id AND n.source = :source "
            + "AND n.fingerprint = :fingerprint"
        ),
        {"tenant_id": tenant_id, "source": source, "fingerprint": print_value},
    ).fetchone()


def _as_utc(value: Any) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
    return _parse_observed(value)


def _insert_raw(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor_id: UUID,
    payload: dict[str, Any],
) -> UUID:
    raw_id = uuid4()
    connection.execute(
        text(
            """
            INSERT INTO events.raw (
                id, tenant_id, payload, digest, received_at,
                created_at, created_by, record_version
            )
            VALUES (
                :id, :tenant_id, CAST(:payload AS jsonb), :digest, now(),
                now(), :actor_id, 1
            )
            """
        ),
        {
            "id": raw_id,
            "tenant_id": tenant_id,
            "payload": _dump(payload),
            "digest": payload_digest(payload),
            "actor_id": actor_id,
        },
    )
    return raw_id


def _upsert_one(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    correlation_id: UUID | None,
) -> tuple[dict[str, Any], bool]:
    cleaned = _validate_body(body)
    actor_id = _actor_id(connection, actor)
    print_value = fingerprint(
        source=cleaned["source"],
        external_id=cleaned["external_id"],
        event_class=cleaned["event_class"],
        resource=cleaned["resource"],
    )
    raw_id = _insert_raw(
        connection, tenant_id=tenant_id, actor_id=actor_id, payload=cleaned["raw"]
    )
    existing = _find_by_fingerprint(
        connection, tenant_id, cleaned["source"], print_value
    )
    previous_status = existing.status if existing is not None else None
    if existing is not None:
        apply = incoming_wins(
            incoming_observed=cleaned["observed_at"],
            existing_observed=_as_utc(existing.observed_at),
            incoming_status=cleaned["status"],
            existing_status=existing.status,
        )
        existing_ext = _load(getattr(existing, "extensions", None))
        merged_ext = preserve_operator(existing_ext, cleaned["extensions"] or {})
        incoming_has_condition = bool(
            (cleaned["labels"] or {}).get("instance")
            or (cleaned["labels"] or {}).get("metric")
            or (cleaned["metrics"] or {}).get("name")
        )
        existing_fp = getattr(existing, "condition_fingerprint", None)
        merged_fp = cleaned["condition_fingerprint"]
        if existing_fp and not incoming_has_condition:
            merged_fp = existing_fp
        merged_episode = cleaned["episode_id"] or getattr(existing, "episode_id", None)
        connection.execute(
            text(
                """
                UPDATE events.normalized SET
                    occurrence_count = occurrence_count + 1,
                    last_seen = now(),
                    received_at = now(),
                    status = CASE WHEN CAST(:apply AS boolean)
                        THEN CAST(:status AS text) ELSE status END,
                    severity = CASE WHEN CAST(:apply AS boolean)
                        THEN CAST(:severity AS text) ELSE severity END,
                    summary = CASE WHEN CAST(:apply AS boolean)
                        THEN CAST(:summary AS text) ELSE summary END,
                    resource = CASE WHEN CAST(:apply AS boolean)
                        THEN CAST(:resource AS jsonb) ELSE resource END,
                    labels = CASE WHEN CAST(:apply AS boolean)
                        THEN CAST(:labels AS jsonb) ELSE labels END,
                    metrics = CASE WHEN CAST(:apply AS boolean)
                        THEN CAST(:metrics AS jsonb) ELSE metrics END,
                    extensions = CASE WHEN CAST(:apply AS boolean)
                        THEN CAST(:extensions AS jsonb) ELSE extensions END,
                    episode_id = CASE WHEN CAST(:apply AS boolean)
                        THEN CAST(:episode_id AS uuid) ELSE episode_id END,
                    condition_fingerprint = CASE WHEN CAST(:apply AS boolean)
                        THEN CAST(:condition_fingerprint AS text)
                        ELSE condition_fingerprint END,
                    observed_at = CASE WHEN CAST(:apply AS boolean)
                        THEN CAST(:observed_at AS timestamptz) ELSE observed_at END,
                    updated_at = now(),
                    updated_by = :actor_id,
                    record_version = record_version + 1
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {
                "apply": apply,
                "status": cleaned["status"],
                "severity": cleaned["severity"],
                "summary": cleaned["summary"],
                "resource": _dump(cleaned["resource"]),
                "labels": _dump(cleaned["labels"]),
                "metrics": _dump(cleaned["metrics"]),
                "extensions": _dump(merged_ext),
                "episode_id": merged_episode,
                "condition_fingerprint": merged_fp,
                "observed_at": cleaned["observed_at"],
                "actor_id": actor_id,
                "tenant_id": tenant_id,
                "id": existing.id,
            },
        )
        record_event(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            action="event.received",
            resource_type="events.normalized",
            resource_id=str(existing.id),
            correlation_id=correlation_id,
            summary=f"Deduplicated {existing.display_id}",
            created_by=actor_id,
        )
        updated = get_event(connection, tenant_id, existing.id)
        assert updated is not None
        apply_correlation(
            connection,
            tenant_id=tenant_id,
            event=updated,
            previous_status=previous_status,
            actor=actor,
            correlation_id=correlation_id,
        )
        refreshed = get_event(connection, tenant_id, existing.id)
        assert refreshed is not None
        ensure_incident_for_event(
            connection,
            tenant_id=tenant_id,
            event=refreshed,
            actor=actor,
            correlation_id=correlation_id,
        )
        return refreshed, False

    event_id = uuid4()
    display_id = _next_id(connection, tenant_id)
    connection.execute(
        text(
            """
            INSERT INTO events.normalized (
                id, tenant_id, display_id, raw_id, source, external_id,
                event_class, severity, status, summary, resource, labels, metrics,
                fingerprint, condition_fingerprint, episode_id, extensions,
                observed_at, received_at, occurrence_count, last_seen,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :raw_id, :source, :external_id,
                :event_class, :severity, :status, :summary,
                CAST(:resource AS jsonb), CAST(:labels AS jsonb), CAST(:metrics AS jsonb),
                :fingerprint, :condition_fingerprint, CAST(:episode_id AS uuid),
                CAST(:extensions AS jsonb),
                :observed_at, now(), 1, now(),
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": event_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "raw_id": raw_id,
            "source": cleaned["source"],
            "external_id": cleaned["external_id"],
            "event_class": cleaned["event_class"],
            "severity": cleaned["severity"],
            "status": cleaned["status"],
            "summary": cleaned["summary"],
            "resource": _dump(cleaned["resource"]),
            "labels": _dump(cleaned["labels"]),
            "metrics": _dump(cleaned["metrics"]),
            "fingerprint": print_value,
            "condition_fingerprint": cleaned["condition_fingerprint"],
            "episode_id": cleaned["episode_id"],
            "extensions": _dump(cleaned["extensions"]),
            "observed_at": cleaned["observed_at"],
            "actor_id": actor_id,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="event.received",
        resource_type="events.normalized",
        resource_id=str(event_id),
        correlation_id=correlation_id,
        summary=f"Ingested {display_id}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=RECEIVED_TYPE,
        aggregate_id=event_id,
        correlation_id=correlation_id,
        payload={
            "display_id": display_id,
            "source": cleaned["source"],
            "external_id": cleaned["external_id"],
            "fingerprint": print_value,
            "status": cleaned["status"],
        },
        created_by=actor_id,
    )
    created = get_event(connection, tenant_id, event_id)
    assert created is not None
    apply_correlation(
        connection,
        tenant_id=tenant_id,
        event=created,
        previous_status=previous_status,
        actor=actor,
        correlation_id=correlation_id,
    )
    refreshed = get_event(connection, tenant_id, event_id)
    assert refreshed is not None
    ensure_incident_for_event(
        connection,
        tenant_id=tenant_id,
        event=refreshed,
        actor=actor,
        correlation_id=correlation_id,
    )
    refreshed = get_event(connection, tenant_id, event_id)
    assert refreshed is not None
    return refreshed, True


def _bind_idempotency(
    connection: Connection, tenant_id: UUID, key: str, event_ids: list[str]
) -> None:
    connection.execute(
        text(
            """
            INSERT INTO events.idempotency_keys (tenant_id, key, event_ids, created_at)
            VALUES (:tenant_id, :key, CAST(:event_ids AS jsonb), now())
            """
        ),
        {"tenant_id": tenant_id, "key": key, "event_ids": _dump(event_ids)},
    )


def ingest_event(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str,
    correlation_id: UUID | None = None,
) -> tuple[dict[str, Any], bool]:
    existing = find_idempotency(connection, tenant_id, idempotency_key)
    if existing is not None:
        if not existing:
            raise EventValidationError("idempotency key is bound to missing events")
        return existing[0], False
    created, inserted = _upsert_one(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        body=body,
        correlation_id=correlation_id,
    )
    _bind_idempotency(connection, tenant_id, idempotency_key, [created["id"]])
    return created, inserted


def ingest_batch(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    events: list[Any],
    idempotency_key: str,
    correlation_id: UUID | None = None,
) -> list[dict[str, Any]]:
    existing = find_idempotency(connection, tenant_id, idempotency_key)
    if existing is not None:
        return existing
    if not isinstance(events, list) or not events:
        raise EventValidationError("events must be a non-empty array")
    if len(events) > MAX_BATCH:
        raise EventValidationError(f"events batch cannot exceed {MAX_BATCH}")
    created: list[dict[str, Any]] = []
    for item in events:
        if not isinstance(item, dict):
            raise EventValidationError("each event must be an object")
        payload, _inserted = _upsert_one(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            body=item,
            correlation_id=correlation_id,
        )
        created.append(payload)
    _bind_idempotency(connection, tenant_id, idempotency_key, [row["id"] for row in created])
    return created


def apply_operator_action(
    connection: Connection,
    *,
    tenant_id: UUID,
    event_id: UUID,
    actor: str,
    action: str,
    expected_version: int,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    """Close, own, acknowledge, or suppress one event. Actor comes from the token."""
    current = get_event(connection, tenant_id, event_id)
    if current is None:
        raise LookupError("event not found")
    if int(current["record_version"]) != expected_version:
        raise EventVersionConflict("If-Match does not match the current record_version")
    planned = plan_operator_action(
        status=str(current.get("status") or ""),
        suppressed=bool(current.get("suppressed")),
        extensions=current.get("extensions") or {},
        action=action,
        actor=actor,
        now=datetime.now(UTC).isoformat(),
    )
    if not planned["changed"]:
        return current
    actor_id = _actor_id(connection, actor)
    updated = connection.execute(
        text(
            """
            UPDATE events.normalized SET
                status = :status,
                suppressed = :suppressed,
                extensions = CAST(:extensions AS jsonb),
                updated_at = now(),
                updated_by = :actor_id,
                record_version = record_version + 1
            WHERE tenant_id = :tenant_id
              AND id = :id
              AND record_version = :expected
            """
        ),
        {
            "status": planned["status"],
            "suppressed": planned["suppressed"],
            "extensions": _dump(planned["extensions"]),
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": event_id,
            "expected": expected_version,
        },
    )
    if updated.rowcount != 1:
        raise EventVersionConflict("If-Match does not match the current record_version")
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action=planned["audit_action"],
        resource_type="events.normalized",
        resource_id=str(event_id),
        correlation_id=correlation_id,
        summary=f"{planned['audit_action']} {current['display_id']}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=planned["audit_action"],
        aggregate_id=event_id,
        correlation_id=correlation_id,
        payload={"display_id": current["display_id"], "action": action},
        created_by=actor_id,
    )
    refreshed = get_event(connection, tenant_id, event_id)
    assert refreshed is not None
    return refreshed
