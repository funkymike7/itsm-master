"""Bind PostgreSQL RLS to a verified tenant id (never a request body)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

# Isolation inventory (ITSM-ISO-001). Valkey and SeaweedFS are not in default
# Compose. When they land, keys and objects MUST use these prefixes. Grafana
# and Compose profile `obs` stay off.
CACHE_KEY_PREFIX_TEMPLATE = "tenant:{tenant_id}:"
OBJECT_KEY_PREFIX_TEMPLATE = "tenant/{tenant_id}/"


def require_tenant_id(tenant_id: UUID | None) -> UUID:
    if tenant_id is None:
        raise ValueError(
            "tenant_id is required; tenant is taken from authenticated context, never the body"
        )
    return tenant_id


def set_tenant_guc(
    connection: Connection,
    tenant_id: UUID | None,
    *,
    transaction_local: bool = True,
) -> None:
    """Set session GUC app.tenant_id used by RLS policies."""
    require_tenant_id(tenant_id)
    connection.execute(
        text("SELECT set_config('app.tenant_id', :tid, :local)"),
        {"tid": str(tenant_id), "local": transaction_local},
    )


def set_tenant_guc_psycopg(conn: object, tenant_id: UUID | None) -> None:
    """psycopg Connection variant used by isolation tests and seed tooling."""
    require_tenant_id(tenant_id)
    conn.execute(  # type: ignore[union-attr]
        "SELECT set_config('app.tenant_id', %s, true)",
        [str(tenant_id)],
    )


def cache_key(tenant_id: UUID | None, suffix: str) -> str:
    """Valkey/cache key when a cache is deployed. Prefix is tenant-scoped."""
    tid = require_tenant_id(tenant_id)
    cleaned = suffix.lstrip(":")
    if not cleaned:
        raise ValueError("cache key suffix is required")
    return f"tenant:{tid}:{cleaned}"


def object_key_prefix(tenant_id: UUID | None) -> str:
    """SeaweedFS/object prefix when profile `objects` is enabled (ADR-0006)."""
    tid = require_tenant_id(tenant_id)
    return f"tenant/{tid}/"
