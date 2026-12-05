"""Lab permission matrix for Operational Intelligence HTTP. Not production IAM."""

from __future__ import annotations

from collections.abc import Iterable

from itsm_api.modules.intelligence.common import IntelligenceValidationError

# Spec §14 roles. Lab JWTs today mint `engineer` / `tenant_admin`.
# integration_writer may ingest events but cannot read OI collections.
OI_ROLES = frozenset(
    {
        "integration_writer",
        "noc_operator",
        "engineer",
        "knowledge_author",
        "independent_reviewer",
        "policy_admin",
        "remediation_approver",
        "auditor",
        "tenant_admin",
    }
)

ACTION_ROLES: dict[str, frozenset[str]] = {
    "read": frozenset(
        {
            "engineer",
            "noc_operator",
            "auditor",
            "tenant_admin",
            "knowledge_author",
            "independent_reviewer",
            "policy_admin",
            "remediation_approver",
        }
    ),
    "write": frozenset(
        {
            "engineer",
            "policy_admin",
            "tenant_admin",
            "knowledge_author",
        }
    ),
    "approve": frozenset(
        {
            "independent_reviewer",
            "tenant_admin",
            "remediation_approver",
        }
    ),
    "execute": frozenset({"remediation_approver", "tenant_admin"}),
    "export": frozenset({"auditor", "tenant_admin", "engineer"}),
}

ACTIONS = tuple(ACTION_ROLES)


def has_oi_permission(roles: Iterable[str], action: str) -> bool:
    allowed = ACTION_ROLES.get(action)
    if allowed is None:
        return False
    return any(role in allowed for role in roles)


def require_oi_permission(roles: Iterable[str], action: str) -> None:
    if not has_oi_permission(roles, action):
        raise IntelligenceValidationError(
            f"role cannot perform intelligence action {action}",
            code="oi_forbidden",
        )
