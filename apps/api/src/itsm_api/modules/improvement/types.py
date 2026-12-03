"""Improvement states, outbox types, and fail-closed errors. Not spec §18 ROI."""

from __future__ import annotations

OPENED = "improvement.opened"
VERIFIED = "improvement.verified"
TRANSITIONED = "improvement.transitioned"

STATES = (
    "identified",
    "assessing",
    "in_progress",
    "verified",
    "closed",
    "cancelled",
)

OPEN_STATES = ("identified", "assessing", "in_progress")

TRANSITIONS: dict[str, frozenset[str]] = {
    "identified": frozenset({"assessing", "cancelled"}),
    "assessing": frozenset({"in_progress", "cancelled"}),
    "in_progress": frozenset({"verified", "cancelled"}),
    "verified": frozenset({"closed"}),
    "closed": frozenset(),
    "cancelled": frozenset(),
}

LINK_KINDS = (
    "incident_id",
    "pir_id",
    "problem_id",
    "change_id",
    "release_id",
)


class ImprovementValidationError(ValueError):
    """Request body is not a valid improvement payload."""


class TransitionError(ValueError):
    code = "invalid_transition"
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
