"""Shared intelligence helpers. Tenant always comes from the caller GUC."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.events.types import EventValidationError


class IntelligenceValidationError(EventValidationError):
    """Intelligence input or policy check failed."""

    def __init__(self, message: str, *, code: str = "invalid_intelligence") -> None:
        super().__init__(message)
        self.code = code


class SelfApprovalError(PermissionError):
    """Author cannot approve or publish their own proposal."""

    code = "self_approval_forbidden"


DISPLAY_PREFIXES = {
    "schedule": "SCH",
    "run": "RUN",
    "source": "SRC",
    "proposal": "PRP",
    "feedback": "FBK",
    "replay": "RPL",
    "calibration": "CAL",
    "remediation": "REM",
    "attempt": "RAT",
}


def utcnow(now: datetime | None = None) -> datetime:
    if now is not None:
        if now.tzinfo is None:
            return now.replace(tzinfo=UTC)
        return now.astimezone(UTC)
    return datetime.now(UTC)


def iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def next_display(connection: Connection, tenant_id: UUID, kind: str) -> str:
    prefix = DISPLAY_PREFIXES[kind]
    row = connection.execute(
        text(
            """
            INSERT INTO intelligence.display_counters (tenant_id, kind, last_value)
            VALUES (:tenant_id, :kind, 1)
            ON CONFLICT (tenant_id, kind) DO UPDATE
            SET last_value = intelligence.display_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id, "kind": kind},
    ).fetchone()
    assert row is not None
    return f"{prefix}-{int(row.last_value):07d}"


def dump_row(row: Any) -> dict[str, Any]:
    from decimal import Decimal
    from uuid import UUID as UuidType

    payload = dict(row)
    for key, value in list(payload.items()):
        if isinstance(value, UuidType):
            payload[key] = str(value)
        elif isinstance(value, Decimal):
            payload[key] = float(value)
        elif hasattr(value, "isoformat") and not isinstance(value, str):
            payload[key] = value.isoformat()
    return payload
