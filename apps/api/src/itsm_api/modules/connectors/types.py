"""Connector registry constants and fail-closed errors."""

from __future__ import annotations

CONNECTOR_REGISTERED = "connector.registered"
TARGET_REGISTERED = "target.registered"
LAB_ENVIRONMENT = "lab"
PLATFORMS = frozenset(
    {
        "mock",
        "windows",
        "linux",
        "kubernetes",
        "aws",
        "azure",
        "gcp",
        "oci",
        "ibmi",
    }
)
MODES = frozenset({"mock", "live_read"})


class ConnectorValidationError(ValueError):
    """Request body is not a valid connector or target."""


class IdentityUnavailableError(RuntimeError):
    code = "identity_unavailable"
    http_status = 503
    title = "Service Unavailable"


class AuditUnavailableError(RuntimeError):
    code = "audit_unavailable"
    http_status = 503
    title = "Service Unavailable"


class TargetNotAllowedError(PermissionError):
    code = "target_not_allowed"
    http_status = 403
    title = "Forbidden"


class ConnectorCapabilityError(LookupError):
    code = "capability_unsupported"
    http_status = 422
    title = "Unprocessable Entity"


class ConnectorTargetMissingError(LookupError):
    code = "target_not_found"
    http_status = 404
    title = "Not Found"


class CredentialUnavailableError(RuntimeError):
    code = "credential_unavailable"
    http_status = 503
    title = "Service Unavailable"


class PolicyUnavailableError(RuntimeError):
    code = "policy_unavailable"
    http_status = 503
    title = "Service Unavailable"


class ConnectorUnavailableError(RuntimeError):
    code = "connector_unavailable"
    http_status = 503
    retryable = True
    title = "Service Unavailable"
