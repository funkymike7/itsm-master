"""Operator actions on an existing event. Tenant stays on the connection."""

from __future__ import annotations

from typing import Any

from itsm_api.modules.events.types import EventValidationError

OPERATOR_ACTIONS = ("close", "own", "acknowledge", "suppress")

_AUDIT = {
    "close": "event.cleared",
    "own": "event.assigned",
    "acknowledge": "event.acknowledged",
    "suppress": "event.suppressed",
}


class EventVersionConflict(Exception):
    """If-Match does not match the current record_version."""


def preserve_operator(existing: Any, incoming: Any) -> dict[str, Any]:
    """Merge collector extensions without letting them replace an operator."""
    base = existing if isinstance(existing, dict) else {}
    extra = incoming if isinstance(incoming, dict) else {}
    merged = {**base, **extra}
    current = base.get("operator")
    if isinstance(current, dict):
        merged["operator"] = dict(current)
    return merged


def plan_operator_action(
    *,
    status: str,
    suppressed: bool,
    extensions: Any,
    action: str,
    actor: str,
    now: str,
) -> dict[str, Any]:
    """Return the next status, suppress flag, and extensions. No database."""
    if action not in OPERATOR_ACTIONS:
        raise EventValidationError("action must be close, own, acknowledge, or suppress")
    if not actor.strip():
        raise EventValidationError("actor is required")
    base = extensions if isinstance(extensions, dict) else {}
    current = base.get("operator")
    operator = dict(current) if isinstance(current, dict) else {}
    next_status = status
    next_suppressed = suppressed
    if action == "close":
        next_status = "cleared"
    elif action == "own":
        if operator.get("owner") != actor:
            operator["owner"] = actor
            operator["owned_at"] = now
    elif action == "acknowledge":
        if not operator.get("acknowledged_by"):
            operator["acknowledged_by"] = actor
            operator["acknowledged_at"] = now
    else:
        next_suppressed = True
    next_extensions = {**base, "operator": operator} if operator else dict(base)
    changed = (
        next_status != status
        or next_suppressed != suppressed
        or next_extensions != base
    )
    return {
        "status": next_status,
        "suppressed": next_suppressed,
        "extensions": next_extensions,
        "changed": changed,
        "audit_action": _AUDIT[action],
    }
