"""Release states, lab-only environment, and fail-closed errors."""

from __future__ import annotations

import ipaddress
import re

CREATED = "release.created"
COMPLETED = "release.completed"
DEPLOYMENT_RECORDED = "deployment.recorded"

STATES = ("planned", "in_progress", "deployed", "failed", "cancelled")
DEPLOYMENT_STATUSES = ("recorded", "succeeded", "failed")
ENVIRONMENTS = frozenset({"lab"})

TRANSITIONS: dict[str, frozenset[str]] = {
    "planned": frozenset({"in_progress", "cancelled"}),
    "in_progress": frozenset({"deployed", "failed", "cancelled"}),
    "deployed": frozenset(),
    "failed": frozenset(),
    "cancelled": frozenset(),
}

_LABEL = re.compile(r"^[A-Za-z][A-Za-z0-9._:/-]{0,127}$")
_FORBIDDEN_FRAGMENTS = (
    "://",
    "@",
    " ",
    "\\",
    ";",
    "|",
    "`",
    "$(",
    "kubectl",
    "docker.sock",
    "/var/run",
    "169.254",
    "127.0.0.1",
    "0.0.0.0",
)


class ReleaseValidationError(ValueError):
    """Request body is not a valid release or deployment payload."""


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


def validate_target_ref(raw: str) -> str:
    """Inventory id or synthetic label. Reject unmanaged hosts and URLs."""
    value = (raw or "").strip()
    if not value:
        raise ReleaseValidationError("target_ref is required")
    lowered = value.lower()
    if any(fragment in lowered or fragment in value for fragment in _FORBIDDEN_FRAGMENTS):
        raise ReleaseValidationError("target_ref is not a lab inventory id or synthetic label")
    if lowered in {"localhost", "metadata", "metadata.google.internal"}:
        raise ReleaseValidationError("target_ref is not a lab inventory id or synthetic label")
    host = value.split("/")[0].split(":")[0]
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ReleaseValidationError("target_ref is not a lab inventory id or synthetic label")
    if "." in host and not lowered.endswith(".lab.itsm.local") and "/" not in value:
        raise ReleaseValidationError("target_ref is not a lab inventory id or synthetic label")
    if not _LABEL.fullmatch(value):
        raise ReleaseValidationError("target_ref is not a lab inventory id or synthetic label")
    return value
