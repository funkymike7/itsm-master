"""Server-side change state machine. Urgency never bypasses authorization."""

from __future__ import annotations

CHANGE_TYPES = ("standard", "normal", "emergency")
RISK_VALUES = frozenset({"low", "medium", "high", "critical"})
IMPACT_VALUES = frozenset({"low", "medium", "high", "critical"})
URGENCY_VALUES = frozenset({"low", "medium", "high", "critical"})

STATES = (
    "draft",
    "assessed",
    "awaiting_approval",
    "authorized",
    "scheduled",
    "implementing",
    "validating",
    "completed",
    "failed",
    "cancelled",
    "reviewed",
)

TRANSITIONS: dict[str, frozenset[str]] = {
    "draft": frozenset({"assessed", "cancelled"}),
    "assessed": frozenset({"awaiting_approval", "authorized", "cancelled"}),
    "awaiting_approval": frozenset({"authorized", "cancelled"}),
    "authorized": frozenset({"scheduled", "cancelled"}),
    "scheduled": frozenset({"implementing", "cancelled"}),
    "implementing": frozenset({"validating", "failed", "cancelled"}),
    "validating": frozenset({"completed", "failed"}),
    "completed": frozenset({"reviewed"}),
    "failed": frozenset({"reviewed"}),
    "cancelled": frozenset(),
    "reviewed": frozenset(),
}


class TransitionError(ValueError):
    """Requested state change is not allowed."""


class ChangeValidationError(ValueError):
    """Request body is not valid for a change record."""


def canonicalize_type(raw: str | None) -> str:
    if raw is None or not str(raw).strip():
        raise ChangeValidationError("change_type is required")
    key = str(raw).strip().lower()
    if key not in CHANGE_TYPES:
        raise ChangeValidationError(f"unknown change_type: {raw}")
    return key


def canonicalize_enum(raw: str | None, *, field: str, allowed: frozenset[str]) -> str | None:
    if raw is None or not str(raw).strip():
        return None
    key = str(raw).strip().lower()
    if key not in allowed:
        raise ChangeValidationError(f"unknown {field}: {raw}")
    return key


def validate_transition(
    current: str,
    target: str,
    *,
    change_type: str,
    change_model: str | None,
    reason: str | None,
    review: str | None,
) -> None:
    if current not in TRANSITIONS:
        raise TransitionError(f"unknown current state: {current}")
    if target not in STATES:
        raise TransitionError(f"unknown target state: {target}")
    if target not in TRANSITIONS[current]:
        raise TransitionError(f"cannot transition from {current} to {target}")
    if target in {"scheduled", "implementing"} and current not in {"authorized", "scheduled"}:
        raise TransitionError("authorization is required before scheduling or implementing")
    if target == "authorized" and current == "assessed":
        if change_type != "standard":
            raise TransitionError(
                "normal and emergency changes must be authorized from awaiting_approval"
            )
        if not (change_model and str(change_model).strip()):
            raise TransitionError(
                "standard changes require a documented change_model to preauthorize"
            )
    if target in {"cancelled", "failed"} and not (reason and reason.strip()):
        raise TransitionError("reason is required for this transition")
    if target == "reviewed" and not (review and review.strip()):
        raise TransitionError("post_implementation_review is required")
