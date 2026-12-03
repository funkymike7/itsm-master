"""Executive dashboard metric keys and documented denominators."""

from __future__ import annotations

SNAPSHOT_RECORDED = "dashboard.snapshot_recorded"

PRIORITIES = ("P1", "P2", "P3", "P4")

OPEN_INCIDENT_STATES_EXCLUDED = ("resolved", "closed", "cancelled")
MAJOR_ACTIVE_STATUSES = ("declared", "active")
REQUEST_BACKLOG_STATES_EXCLUDED = ("fulfilled", "rejected", "cancelled")
IMPROVEMENT_OPEN_STATES = ("identified", "assessing", "in_progress")

DENOMINATORS = {
    "open_incidents_by_priority": (
        "Incidents whose state is not resolved, closed, or cancelled, counted per P1–P4. "
        "Missing priorities are 0."
    ),
    "sla_paused_count": "SLA timers whose status is paused.",
    "sla_breach_count": "Rows in sla.breaches for this tenant.",
    "major_incident_active_count": ("Major-incident overlays whose status is declared or active."),
    "change_failure_recorded_count": "Change records whose state is failed.",
    "request_backlog_count": (
        "Service requests whose state is not fulfilled, rejected, or cancelled."
    ),
    "request_backlog_oldest_age_seconds": (
        "Whole seconds since created_at of the oldest backlog request; 0 when the backlog is empty."
    ),
    "asset_in_use_count": "IT assets whose lifecycle is in_use.",
    "release_in_progress_count": "Release records whose state is in_progress.",
    "improvement_open_count": (
        "Improvement records whose state is identified, assessing, or in_progress."
    ),
}


class IdentityUnavailableError(RuntimeError):
    code = "identity_unavailable"
    http_status = 503
    title = "Service Unavailable"


class AuditUnavailableError(RuntimeError):
    code = "audit_unavailable"
    http_status = 503
    title = "Service Unavailable"
