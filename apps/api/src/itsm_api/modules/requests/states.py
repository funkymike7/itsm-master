"""Request and work-order state machines."""

from __future__ import annotations

REQUEST_STATES = (
    "submitted",
    "awaiting_approval",
    "fulfilling",
    "fulfilled",
    "rejected",
    "cancelled",
)

REQUEST_TRANSITIONS: dict[str, frozenset[str]] = {
    "submitted": frozenset({"awaiting_approval", "fulfilling", "cancelled"}),
    "awaiting_approval": frozenset({"fulfilling", "rejected"}),
    "fulfilling": frozenset({"fulfilled", "cancelled"}),
    "fulfilled": frozenset(),
    "rejected": frozenset(),
    "cancelled": frozenset(),
}

WORK_ORDER_STATES = (
    "queued",
    "assigned",
    "in_progress",
    "blocked",
    "completed",
    "cancelled",
)

WORK_ORDER_TRANSITIONS: dict[str, frozenset[str]] = {
    "queued": frozenset({"assigned", "cancelled"}),
    "assigned": frozenset({"in_progress", "cancelled"}),
    "in_progress": frozenset({"blocked", "completed", "cancelled"}),
    "blocked": frozenset({"in_progress", "cancelled"}),
    "completed": frozenset(),
    "cancelled": frozenset(),
}

OPEN_WORK_ORDERS = frozenset({"queued", "assigned", "in_progress", "blocked"})


class TransitionError(ValueError):
    """Requested state change is not allowed."""


class RequestValidationError(ValueError):
    """Request body is not valid."""


class EntitlementError(PermissionError):
    """Sensitive offering requires an explicit entitlement match."""


class VersionConflict(Exception):
    def __init__(self, current_version: int) -> None:
        super().__init__("record_version mismatch")
        self.current_version = current_version


def validate_request_transition(
    current: str,
    target: str,
    *,
    requires_approval: bool,
    reason: str | None,
) -> None:
    if current not in REQUEST_TRANSITIONS:
        raise TransitionError(f"unknown current state: {current}")
    if target not in REQUEST_STATES:
        raise TransitionError(f"unknown target state: {target}")
    if target not in REQUEST_TRANSITIONS[current]:
        raise TransitionError(f"cannot transition from {current} to {target}")
    if current == "submitted" and target == "fulfilling" and requires_approval:
        raise TransitionError("this offering requires approval before fulfillment")
    if target in {"cancelled", "rejected"} and not (reason and reason.strip()):
        raise TransitionError("reason is required for this transition")


def validate_work_order_transition(
    current: str,
    target: str,
    *,
    reason: str | None,
    dependency_complete: bool,
) -> None:
    if current not in WORK_ORDER_TRANSITIONS:
        raise TransitionError(f"unknown current state: {current}")
    if target not in WORK_ORDER_STATES:
        raise TransitionError(f"unknown target state: {target}")
    if target not in WORK_ORDER_TRANSITIONS[current]:
        raise TransitionError(f"cannot transition from {current} to {target}")
    if target == "in_progress" and not dependency_complete:
        raise TransitionError("predecessor work order is not completed")
    if target in {"cancelled", "blocked"} and not (reason and reason.strip()):
        raise TransitionError("reason is required for this transition")
