"""Server-side problem state machine. Humans confirm root cause."""

from __future__ import annotations

STATES = (
    "identified",
    "assessing",
    "investigating",
    "known_error",
    "corrective_action_planned",
    "resolved",
    "closed",
)

TRANSITIONS: dict[str, frozenset[str]] = {
    "identified": frozenset({"assessing"}),
    "assessing": frozenset({"investigating", "identified"}),
    "investigating": frozenset({"known_error", "assessing"}),
    "known_error": frozenset({"corrective_action_planned", "investigating"}),
    "corrective_action_planned": frozenset({"resolved", "known_error"}),
    "resolved": frozenset({"closed", "investigating"}),
    "closed": frozenset({"investigating"}),
}


class TransitionError(ValueError):
    """Requested state change is not allowed."""


class ProblemValidationError(ValueError):
    """Request body is not valid for a problem record."""


def validate_transition(
    current: str, target: str, *, reason: str | None, confirmed_cause: str | None
) -> None:
    if current not in TRANSITIONS:
        raise TransitionError(f"unknown current state: {current}")
    if target not in STATES:
        raise TransitionError(f"unknown target state: {target}")
    if target not in TRANSITIONS[current]:
        raise TransitionError(f"cannot transition from {current} to {target}")
    if target == "closed" and current != "resolved":
        raise TransitionError("close is only allowed from resolved")
    if target == "known_error" and not (confirmed_cause and confirmed_cause.strip()):
        raise TransitionError("confirmed_cause is required to record a known error")
    reopen = current in {"resolved", "closed"} and target == "investigating"
    if reopen and not (reason and reason.strip()):
        raise TransitionError("reason is required for this transition")
