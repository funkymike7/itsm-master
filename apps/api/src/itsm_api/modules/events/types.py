"""Event ingest constants, fingerprint, and validation errors."""

from __future__ import annotations

import hashlib
import json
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
