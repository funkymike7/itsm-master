"""Event ingest constants, fingerprint, and validation errors."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

SEVERITIES = ("critical", "major", "minor", "warning", "info")
STATUSES = ("open", "cleared")
MAX_BATCH = 100
TIME_WINDOW_SECONDS = 900
CORRELATION_MAX_DEPTH = 4
FLAP_THRESHOLD = 3
WINDOW_SCOPES = ("ci", "service")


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


def condition_fingerprint(
    *,
    source: str,
    event_class: str,
    resource: Any,
    instance: str = "",
    metric: str = "",
) -> str:
    """Stable condition identity. Excludes external_id, severity, time, status."""
    return payload_digest(
        {
            "source": source,
            "event_class": event_class,
            "resource": resource or {},
            "instance": instance or "",
            "metric": metric or "",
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


def resource_identity(resource: Any) -> str:
    if not isinstance(resource, dict):
        return ""
    return str(resource.get("identity") or "").strip()


def resource_service_id(resource: Any) -> str:
    if not isinstance(resource, dict):
        return ""
    return str(resource.get("service_id") or "").strip()


def correlation_key(labels: Any) -> str:
    if not isinstance(labels, dict):
        return ""
    return str(labels.get("correlation_key") or "").strip()


def should_correlate(
    *,
    identity: str,
    peer_identity: str,
    topology: set[str],
    key: str,
    peer_key: str,
    peer_topology: set[str] | None = None,
) -> bool:
    """Same CI, shared explicit key, or a bounded topology neighborhood either way."""
    if identity and peer_identity and identity == peer_identity:
        return True
    if key and peer_key and key == peer_key:
        return True
    if identity and peer_identity:
        if peer_identity in topology or identity in (peer_topology or set()):
            return True
    return False


def maintenance_matches(
    *,
    scope_type: str,
    scope_id: str,
    identity: str,
    service_id: str,
    observed_at: datetime,
    starts_at: datetime,
    ends_at: datetime,
) -> bool:
    if observed_at < starts_at or observed_at > ends_at:
        return False
    if scope_type == "ci":
        return bool(identity) and identity == scope_id
    if scope_type == "service":
        return bool(service_id) and service_id == scope_id
    return False
