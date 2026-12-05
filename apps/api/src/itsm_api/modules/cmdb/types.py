"""CI classes, relationship types, source precedence, and cycle rules."""

from __future__ import annotations

DEVICE_CLASSES = (
    "linux_virtual_machine",
    "linux_container",
    "windows_virtual_machine",
    "windows_container",
    "aws_virtual_machine",
    "aws_container",
    "azure_virtual_machine",
    "azure_container",
)

CI_CLASSES = (
    "business_service",
    "application_service",
    "cluster",
    "namespace",
    "workload",
    "host",
    "database",
    "network",
    "cloud_resource",
    "software",
    *DEVICE_CLASSES,
)

SERVICE_CLASSES = frozenset({"business_service", "application_service"})

RELATIONSHIP_TYPES = (
    "depends_on",
    "runs_on",
    "hosted_by",
    "connects_to",
    "contains",
    "managed_by",
    "provides_service",
)

# Directed cycles are inappropriate on these types. connects_to may loop.
HIERARCHICAL_TYPES = frozenset({"depends_on", "contains", "runs_on", "hosted_by"})

# If X fails, follow inbound needs-X and outbound children/services of X.
IMPACT_INBOUND = frozenset({"depends_on", "runs_on", "hosted_by"})
IMPACT_OUTBOUND = frozenset({"contains", "provides_service"})

LIFECYCLES = ("ordered", "in_service", "retired", "stale")
RECONCILIATION_STATUSES = ("ok", "conflict", "stale")

# Higher wins. Later adapters default below synthetic_lab.
SOURCE_PRECEDENCE = {
    "manual": 100,
    "synthetic_lab": 50,
}

DEFAULT_MAX_DEPTH = 8
HARD_MAX_DEPTH = 16


class CmdbValidationError(ValueError):
    """Request body is not valid."""


class CycleError(ValueError):
    """Hierarchical relationship would form a cycle."""


class DuplicateIdentityError(ValueError):
    """(source, external_id) is already bound in this tenant."""


class VersionConflict(Exception):
    def __init__(self, current_version: int) -> None:
        super().__init__("record_version mismatch")
        self.current_version = current_version


def source_rank(source: str) -> int:
    return SOURCE_PRECEDENCE.get(str(source or "").strip().lower(), 0)


def clamp_depth(raw: int | None) -> int:
    if raw is None:
        return DEFAULT_MAX_DEPTH
    if raw < 1:
        return 1
    if raw > HARD_MAX_DEPTH:
        return HARD_MAX_DEPTH
    return raw
