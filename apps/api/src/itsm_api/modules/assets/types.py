"""Asset lifecycle allowlist and fail-closed errors."""

from __future__ import annotations

REGISTERED = "asset.registered"
LIFECYCLE_CHANGED = "asset.lifecycle_changed"

LIFECYCLES = (
    "ordered",
    "received",
    "in_use",
    "in_repair",
    "retired",
    "disposed",
)

# disposed is terminal except documented reopen to retired.
TRANSITIONS: dict[str, frozenset[str]] = {
    "ordered": frozenset({"received"}),
    "received": frozenset({"in_use", "retired"}),
    "in_use": frozenset({"in_repair", "retired"}),
    "in_repair": frozenset({"in_use", "retired"}),
    "retired": frozenset({"disposed"}),
    "disposed": frozenset({"retired"}),
}


class AssetValidationError(ValueError):
    """Request body is not a valid asset payload."""


class TransitionError(ValueError):
    code = "invalid_transition"
    http_status = 409
    title = "Conflict"


class VersionConflict(Exception):
    def __init__(self, current_version: int) -> None:
        super().__init__("record_version mismatch")
        self.current_version = current_version


class IdentityUnavailableError(RuntimeError):
    code = "identity_unavailable"
    http_status = 503
    title = "Service Unavailable"


class AuditUnavailableError(RuntimeError):
    code = "audit_unavailable"
    http_status = 503
    title = "Service Unavailable"
