"""Configurable impact/urgency matrix from the governing spec §5."""

from __future__ import annotations

IMPACT_ALIASES: dict[str, str] = {
    "enterprise": "enterprise",
    "multiple_services": "multiple_services",
    "multiple-services": "multiple_services",
    "department": "department",
    "individual": "individual",
    "critical": "enterprise",
    "high": "multiple_services",
    "medium": "department",
    "low": "individual",
}

URGENCY_VALUES = frozenset({"critical", "high", "medium", "low"})

# Spec §5: rows = impact (enterprise … individual), columns = urgency.
PRIORITY_MATRIX: dict[tuple[str, str], str] = {
    ("enterprise", "critical"): "P1",
    ("enterprise", "high"): "P1",
    ("enterprise", "medium"): "P2",
    ("enterprise", "low"): "P3",
    ("multiple_services", "critical"): "P1",
    ("multiple_services", "high"): "P2",
    ("multiple_services", "medium"): "P2",
    ("multiple_services", "low"): "P3",
    ("department", "critical"): "P2",
    ("department", "high"): "P2",
    ("department", "medium"): "P3",
    ("department", "low"): "P4",
    ("individual", "critical"): "P3",
    ("individual", "high"): "P3",
    ("individual", "medium"): "P4",
    ("individual", "low"): "P4",
}


class PriorityError(ValueError):
    """Impact or urgency is not in the matrix."""


def canonicalize_impact(raw: str | None) -> str:
    if raw is None or not str(raw).strip():
        raise PriorityError("impact is required")
    key = str(raw).strip().lower().replace(" ", "_")
    if key not in IMPACT_ALIASES:
        raise PriorityError(f"unknown impact: {raw}")
    return IMPACT_ALIASES[key]


def canonicalize_urgency(raw: str | None) -> str:
    if raw is None or not str(raw).strip():
        raise PriorityError("urgency is required")
    key = str(raw).strip().lower()
    if key not in URGENCY_VALUES:
        raise PriorityError(f"unknown urgency: {raw}")
    return key


def calculate_priority(impact: str, urgency: str) -> str:
    canon_impact = canonicalize_impact(impact)
    canon_urgency = canonicalize_urgency(urgency)
    return PRIORITY_MATRIX[(canon_impact, canon_urgency)]
