"""SLA constants and errors."""

from __future__ import annotations

CLOCK_TYPES = ("response", "restore")
TIMER_STATUSES = ("running", "paused", "met", "breached", "cancelled")
DEFAULT_PAUSE_STATES = (
    "pending_customer",
    "pending_vendor",
    "pending_change",
    "pending_approval",
)
PRIORITIES = ("P1", "P2", "P3", "P4")


class SlaValidationError(ValueError):
    """Request body is not valid."""
