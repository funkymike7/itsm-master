"""Lab report metric keys and documented denominators. Not Grafana."""

from __future__ import annotations

OPEN_INCIDENT_STATES_EXCLUDED = ("resolved", "closed", "cancelled")
TREND_KEY = "open_events"
TREND_DAYS = 7

CARD_KEYS = (
    "open_incidents",
    "sla_timers",
    "sla_breaches",
    "open_events",
    "oi_assessments",
)

CARD_SOURCES = {
    "open_incidents": "incidents",
    "sla_timers": "sla_timers",
    "sla_breaches": "sla_breaches",
    "open_events": "events",
    "oi_assessments": "intelligence",
}

CARD_LABELS = {
    "open_incidents": "Open incidents",
    "sla_timers": "SLA timers",
    "sla_breaches": "SLA breaches",
    "open_events": "Open events",
    "oi_assessments": "OI assessments",
}

DENOMINATORS = {
    "open_incidents": (
        "Incidents whose state is not resolved, closed, or cancelled. Counted "
        "from incident.incidents for this tenant."
    ),
    "sla_timers": "Rows in sla.timers for this tenant, any status.",
    "sla_breaches": "Rows in sla.breaches for this tenant.",
    "open_events": (
        "Normalized events whose status is open. Counted from events.normalized for this tenant."
    ),
    "oi_assessments": (
        "Operational Intelligence identification rows in intelligence.assessments "
        "for this tenant. Scores are not authorization."
    ),
}

INCLUDE_ALIASES = {
    "reports": "reports",
    "report": "reports",
    "lab": "reports",
    "lab-reports": "reports",
}
