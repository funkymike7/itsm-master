"""Major-incident overlay constants and fail-closed errors."""

from __future__ import annotations

MAJOR_DECLARED = "incident.major_declared"
MAJOR_STAND_DOWN = "incident.major_stand_down"
PIR_RECORDED = "incident.pir_recorded"
COMM_RECORDED = "incident.communication_recorded"

CADENCES = frozenset({"15m", "30m", "1h", "2h", "4h"})
CHANNELS = frozenset({"status_page", "email", "sms", "slack", "bridge", "other"})
STATUSES = frozenset({"declared", "active", "stand_down"})
TIMELINE_KINDS = frozenset({"declared", "update", "stand_down", "pir_opened"})


class MajorValidationError(ValueError):
    """Request body is not a valid major-incident overlay payload."""


class MajorConflictError(RuntimeError):
    code = "conflict"
    http_status = 409
    title = "Conflict"


class IdentityUnavailableError(RuntimeError):
    code = "identity_unavailable"
    http_status = 503
    title = "Service Unavailable"


class AuditUnavailableError(RuntimeError):
    code = "audit_unavailable"
    http_status = 503
    title = "Service Unavailable"
