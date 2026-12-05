"""Lab report cards and one daily trend. Tenant from GUC. Not observability UI."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import ProgrammingError

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.reports.types import (
    CARD_KEYS,
    CARD_LABELS,
    CARD_SOURCES,
    DENOMINATORS,
    INCLUDE_ALIASES,
    OPEN_INCIDENT_STATES_EXCLUDED,
    TREND_DAYS,
    TREND_KEY,
)


def include_tokens(include: str | None) -> set[str]:
    if not include:
        return set()
    tokens: set[str] = set()
    for part in include.split(","):
        raw = part.strip().lower().replace("_", "-")
        mapped = INCLUDE_ALIASES.get(raw)
        if mapped:
            tokens.add(mapped)
    return tokens


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _scalar(connection: Connection, sql: str, params: dict[str, Any], default: int = 0) -> int:
    try:
        with connection.begin_nested():
            row = connection.execute(text(sql), params).fetchone()
    except ProgrammingError:
        return default
    if row is None or row[0] is None:
        return default
    return int(row[0])


def _utc_today() -> date:
    return datetime.now(UTC).date()


def compute_cards(connection: Connection, tenant_id: UUID) -> dict[str, int]:
    params = {"tenant_id": tenant_id}
    excluded = ", ".join(f"'{state}'" for state in OPEN_INCIDENT_STATES_EXCLUDED)
    open_incidents = _scalar(
        connection,
        f"""
        SELECT COUNT(*) FROM incident.incidents
        WHERE tenant_id = :tenant_id AND state NOT IN ({excluded})
        """,
        params,
    )
    sla_timers = _scalar(
        connection,
        "SELECT COUNT(*) FROM sla.timers WHERE tenant_id = :tenant_id",
        params,
    )
    sla_breaches = _scalar(
        connection,
        "SELECT COUNT(*) FROM sla.breaches WHERE tenant_id = :tenant_id",
        params,
    )
    open_events = _scalar(
        connection,
        """
        SELECT COUNT(*) FROM events.normalized
        WHERE tenant_id = :tenant_id AND status = 'open'
        """,
        params,
    )
    oi_assessments = _scalar(
        connection,
        "SELECT COUNT(*) FROM intelligence.assessments WHERE tenant_id = :tenant_id",
        params,
    )
    return {
        "open_incidents": open_incidents,
        "sla_timers": sla_timers,
        "sla_breaches": sla_breaches,
        "open_events": open_events,
        "oi_assessments": oi_assessments,
    }


def _event_day_counts(connection: Connection, tenant_id: UUID, start: date) -> dict[date, int]:
    counts: dict[date, int] = {}
    try:
        with connection.begin_nested():
            rows = connection.execute(
                text(
                    """
                    SELECT (created_at AT TIME ZONE 'UTC')::date AS bucket_date, COUNT(*)
                    FROM events.normalized
                    WHERE tenant_id = :tenant_id
                      AND status = 'open'
                      AND (created_at AT TIME ZONE 'UTC')::date >= :start
                    GROUP BY 1
                    """
                ),
                {"tenant_id": tenant_id, "start": start},
            ).fetchall()
        for bucket, count in rows:
            counts[bucket] = int(count)
    except ProgrammingError:
        return counts
    return counts


def _upsert_metric(
    connection: Connection,
    *,
    tenant_id: UUID,
    bucket_date: date,
    metric_key: str,
    value: int,
    source: str,
    actor_id: UUID,
) -> None:
    connection.execute(
        text(
            """
            INSERT INTO reporting.lab_daily_metrics (
                id, tenant_id, bucket_date, metric_key, value, source,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :bucket_date, :metric_key, :value, :source,
                now(), :actor_id, now(), :actor_id, 1
            )
            ON CONFLICT (tenant_id, bucket_date, metric_key) DO UPDATE SET
                value = EXCLUDED.value,
                source = EXCLUDED.source,
                updated_at = now(),
                updated_by = EXCLUDED.updated_by,
                record_version = reporting.lab_daily_metrics.record_version + 1
            """
        ),
        {
            "id": uuid4(),
            "tenant_id": tenant_id,
            "bucket_date": bucket_date,
            "metric_key": metric_key,
            "value": value,
            "source": source,
            "actor_id": actor_id,
        },
    )


def refresh_lab_reports(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
) -> dict[str, Any]:
    """Persist today's cards and the 7-day open-event series, then read them."""
    actor_id = _actor_id(connection, actor)
    today = _utc_today()
    start = today - timedelta(days=TREND_DAYS - 1)
    cards = compute_cards(connection, tenant_id)
    for key in CARD_KEYS:
        _upsert_metric(
            connection,
            tenant_id=tenant_id,
            bucket_date=today,
            metric_key=key,
            value=cards[key],
            source=CARD_SOURCES[key],
            actor_id=actor_id,
        )
    day_counts = _event_day_counts(connection, tenant_id, start)
    for offset in range(TREND_DAYS):
        bucket = start + timedelta(days=offset)
        if bucket == today:
            continue
        _upsert_metric(
            connection,
            tenant_id=tenant_id,
            bucket_date=bucket,
            metric_key=TREND_KEY,
            value=day_counts.get(bucket, 0),
            source="events",
            actor_id=actor_id,
        )
    return lab_report_payload(connection, tenant_id, cards=cards, today=today, start=start)


def _stored_trend(connection: Connection, tenant_id: UUID, start: date) -> dict[date, int]:
    counts: dict[date, int] = {}
    try:
        with connection.begin_nested():
            rows = connection.execute(
                text(
                    """
                    SELECT bucket_date, value
                    FROM reporting.lab_daily_metrics
                    WHERE tenant_id = :tenant_id
                      AND metric_key = :metric_key
                      AND bucket_date >= :start
                    ORDER BY bucket_date ASC
                    """
                ),
                {"tenant_id": tenant_id, "metric_key": TREND_KEY, "start": start},
            ).fetchall()
        for bucket, value in rows:
            counts[bucket] = int(value)
    except ProgrammingError:
        return counts
    return counts


def lab_report_payload(
    connection: Connection,
    tenant_id: UUID,
    *,
    cards: dict[str, int] | None = None,
    today: date | None = None,
    start: date | None = None,
) -> dict[str, Any]:
    today = today or _utc_today()
    start = start or (today - timedelta(days=TREND_DAYS - 1))
    live = cards if cards is not None else compute_cards(connection, tenant_id)
    stored = _stored_trend(connection, tenant_id, start)
    points = []
    for offset in range(TREND_DAYS):
        bucket = start + timedelta(days=offset)
        value = live[TREND_KEY] if bucket == today else stored.get(bucket, 0)
        points.append({"date": bucket.isoformat(), "value": value})
    return {
        "id": "lab",
        "tenant_id": str(tenant_id),
        "generated_at": datetime.now(UTC).isoformat(),
        "source": "lab_aggregates",
        "cards": [
            {
                "key": key,
                "label": CARD_LABELS[key],
                "value": live[key],
                "source": CARD_SOURCES[key],
                "denominator": DENOMINATORS[key],
            }
            for key in CARD_KEYS
        ],
        "trend": {
            "key": TREND_KEY,
            "label": "Open events by UTC day",
            "unit": "count",
            "source": "events",
            "denominator": DENOMINATORS[TREND_KEY],
            "points": points,
        },
        "denominators": dict(DENOMINATORS),
        "grafana": False,
        "execute": False,
    }
