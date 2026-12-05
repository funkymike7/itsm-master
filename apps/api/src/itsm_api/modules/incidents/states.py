"""Server-side incident state machine. Never close solely on a job exit code."""

from __future__ import annotations

STATES = (
    "new",
    "classified",
    "assigned",
    "investigating",
    "resolution_proposed",
    "resolution_in_progress",
    "resolved",
    "closed",
    "pending_customer",
    "pending_vendor",
    "pending_change",
    "pending_approval",
    "cancelled",
)

TRANSITIONS: dict[str, frozenset[str]] = {
    "new": frozenset({"classified", "cancelled", "pending_customer"}),
    "classified": frozenset({"assigned", "cancelled"}),
    "assigned": frozenset({"investigating", "cancelled", "pending_customer"}),
    "investigating": frozenset(
        {
            "resolution_proposed",
            "cancelled",
            "pending_customer",
            "pending_vendor",
            "pending_change",
            "pending_approval",
        }
    ),
    "resolution_proposed": frozenset(
        {"resolution_in_progress", "investigating", "cancelled"}
    ),
    "resolution_in_progress": frozenset({"resolved", "investigating", "cancelled"}),
    "resolved": frozenset({"closed", "investigating"}),
    "closed": frozenset({"investigating"}),
    "pending_customer": frozenset({"investigating", "assigned", "cancelled"}),
    "pending_vendor": frozenset({"investigating", "cancelled"}),
    "pending_change": frozenset({"investigating", "cancelled"}),
    "pending_approval": frozenset({"investigating", "cancelled"}),
    "cancelled": frozenset(),
}

PENDING_STATES = frozenset(
    {"pending_customer", "pending_vendor", "pending_change", "pending_approval"}
)
TERMINAL_NO_REOPEN = frozenset({"cancelled"})


class TransitionError(ValueError):
    """Requested state change is not allowed."""


def validate_transition(current: str, target: str, *, reason: str | None) -> None:
    if current not in TRANSITIONS:
        raise TransitionError(f"unknown current state: {current}")
    if target not in STATES:
        raise TransitionError(f"unknown target state: {target}")
    if target not in TRANSITIONS[current]:
        raise TransitionError(f"cannot transition from {current} to {target}")
    if target == "closed" and current != "resolved":
        raise TransitionError("close is only allowed from resolved")
    needs_reason = (
        target in PENDING_STATES
        or target in {"cancelled", "resolved"}
        or (current in {"resolved", "closed"} and target == "investigating")
    )
    if needs_reason and not (reason and reason.strip()):
        raise TransitionError("reason is required for this transition")
