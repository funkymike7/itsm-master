"""Event ingest constants, fingerprint, and validation errors."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

SEVERITIES = ("critical", "major", "minor", "warning", "info")
STATUSES = ("open", "cleared")
MAX_BATCH = 100


class EventValidationError(ValueError):
    """Request body is not valid."""


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def payload_digest(payload: Any) -> str:
    return hashlib.sha256(canonical_json(payload).encode()).hexdigest()


def fingerprint(
    *,
    source: str,
    external_id: str,
    event_class: str,
    resource: Any,
) -> str:
    return payload_digest(
        {
            "source": source,
            "external_id": external_id,
            "event_class": event_class,
            "resource": resource or {},
        }
    )


def incoming_wins(
    *,
    incoming_observed: datetime,
    existing_observed: datetime,
    incoming_status: str,
    existing_status: str,
) -> bool:
    """Newer observed_at wins. Equal timestamps: cleared beats open (late clear)."""
    if incoming_observed > existing_observed:
        return True
    if incoming_observed < existing_observed:
        return False
    return incoming_status == "cleared" and existing_status == "open"
