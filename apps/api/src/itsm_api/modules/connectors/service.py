"""Connector and lab-inventory writes share a transaction with audit."""

from __future__ import annotations

import json
import os
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.audit.service import AuditWriteError, record_event
from itsm_api.modules.connectors.factory import (
    _ensure_sdk_path,
    get_adapter,
    mock_capability_document,
)
from itsm_api.modules.connectors.types import (
    CONNECTOR_REGISTERED,
    LAB_ENVIRONMENT,
    MODES,
    PLATFORMS,
    TARGET_REGISTERED,
    AuditUnavailableError,
    ConnectorCapabilityError,
    ConnectorTargetMissingError,
    ConnectorUnavailableError,
    ConnectorValidationError,
    CredentialUnavailableError,
    IdentityUnavailableError,
    PolicyUnavailableError,
    TargetNotAllowedError,
)
from itsm_api.modules.outbox.service import OutboxWriteError, enqueue
from itsm_api.modules.policy.types import LAB_POLICY_KEY

_CONN_SELECT = """
    SELECT c.id, c.tenant_id, c.display_id, c.platform, c.mode, c.enabled,
           c.capability_document, c.credential_ref_id, c.created_at, c.updated_at,
           c.record_version, r.name AS credential_ref_name
    FROM integration.connectors c
    LEFT JOIN integration.credential_refs r
      ON r.tenant_id = c.tenant_id AND r.id = c.credential_ref_id
"""
_TGT_SELECT = """
    SELECT t.id, t.tenant_id, t.display_id, t.target_id, t.platform, t.environment,
           t.connector_id, t.configuration_item_id, t.labels, t.created_at,
           t.updated_at, t.record_version
    FROM integration.targets t
"""


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _load(value: Any) -> Any:
    if value is None:
        return {}
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        return json.loads(value)
    return value


def _require_actor(actor: str) -> None:
    if not (actor or "").strip():
        raise IdentityUnavailableError("identity context is missing")


def _adapter(*, platform: str, mode: str, credential: str | None = None) -> Any:
    _ensure_sdk_path()
    from _sdk.contract import CapabilityUnsupportedError, TargetNotFoundError

    try:
        return get_adapter(platform=platform, mode=mode, credential=credential)
    except CapabilityUnsupportedError as exc:
        raise ConnectorCapabilityError(str(exc)) from exc
    except TargetNotFoundError as exc:
        raise ConnectorTargetMissingError(str(exc)) from exc


def _require_live_read_policy(connection: Connection, tenant_id: UUID) -> None:
    row = connection.execute(
        text(
            """
            SELECT p.id FROM approval.policies p
            JOIN approval.policy_revisions r
              ON r.tenant_id = p.tenant_id AND r.id = p.current_revision_id
            WHERE p.tenant_id = :tenant_id AND p.policy_key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": LAB_POLICY_KEY},
    ).fetchone()
    if row is None:
        raise PolicyUnavailableError("no bound policy revision for this tenant")


def _resolve_credential(connector: dict[str, Any]) -> str:
    name = connector.get("credential_ref")
    if not name:
        raise CredentialUnavailableError("credential_ref is required for live_read")
    value = os.environ.get(str(name), "")
    if not str(value).strip():
        raise CredentialUnavailableError("credential_ref is unavailable")
    return str(value)


def _live_read_host(labels: Any) -> str:
    _ensure_sdk_path()
    from _sdk.live import HostNotAllowedError, inventory_host

    try:
        return inventory_host(labels)
    except HostNotAllowedError as exc:
        raise TargetNotAllowedError(str(exc)) from exc


def _audit_or_unavailable(**kwargs: Any) -> None:
    try:
        record_event(**kwargs)
    except (AuditWriteError, OutboxWriteError) as exc:
        raise AuditUnavailableError("audit insert failed") from exc


def _next_id(connection: Connection, tenant_id: UUID, *, kind: str) -> str:
    table = {
        "connector": "integration.connector_counters",
        "target": "integration.target_counters",
        "credential": "integration.credential_ref_counters",
    }[kind]
    prefix = {"connector": "CON", "target": "TGT", "credential": "CRF"}[kind]
    row = connection.execute(
        text(
            f"""
            INSERT INTO {table} (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = {table}.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"{prefix}-{int(row.last_value):07d}"


def connector_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "platform": row.platform,
        "mode": row.mode,
        "enabled": bool(row.enabled),
        "capability_document": _load(row.capability_document) or {},
        "credential_ref": row.credential_ref_name,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def target_payload(row: Any) -> dict[str, Any]:
    ci = getattr(row, "configuration_item_id", None)
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "target_id": row.target_id,
        "platform": row.platform,
        "environment": row.environment,
        "connector_id": str(row.connector_id),
        "configuration_item_id": str(ci) if ci else None,
        "labels": _load(row.labels) or {},
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def get_connector(
    connection: Connection, tenant_id: UUID, connector_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_CONN_SELECT + " WHERE c.tenant_id = :tenant_id AND c.id = :id"),
        {"tenant_id": tenant_id, "id": connector_id},
    ).fetchone()
    return connector_payload(row) if row else None


def list_connectors(
    connection: Connection, tenant_id: UUID, *, after: UUID | None, limit: int
) -> list[dict[str, Any]]:
    clauses = ["c.tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if after is not None:
        clauses.append("c.id > :after")
        params["after"] = after
    sql = _CONN_SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY c.id ASC LIMIT :limit"
    rows = connection.execute(text(sql), params).fetchall()
    return [connector_payload(row) for row in rows]


def get_target(connection: Connection, tenant_id: UUID, target_uuid: UUID) -> dict[str, Any] | None:
    row = connection.execute(
        text(_TGT_SELECT + " WHERE t.tenant_id = :tenant_id AND t.id = :id"),
        {"tenant_id": tenant_id, "id": target_uuid},
    ).fetchone()
    return target_payload(row) if row else None


def list_targets(
    connection: Connection, tenant_id: UUID, *, after: UUID | None, limit: int
) -> list[dict[str, Any]]:
    clauses = ["t.tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if after is not None:
        clauses.append("t.id > :after")
        params["after"] = after
    sql = _TGT_SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY t.id ASC LIMIT :limit"
    rows = connection.execute(text(sql), params).fetchall()
    return [target_payload(row) for row in rows]


def find_connector_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT connector_id FROM integration.connector_idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_connector(connection, tenant_id, row.connector_id)


def find_target_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT target_id FROM integration.target_idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_target(connection, tenant_id, row.target_id)


def _bind_credential_ref(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor_id: UUID,
    name: str,
) -> UUID:
    cleaned = name.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned) or "=" in cleaned:
        raise ConnectorValidationError("credential_ref must be an environment variable name")
    existing = connection.execute(
        text(
            """
            SELECT id FROM integration.credential_refs
            WHERE tenant_id = :tenant_id AND name = :name
            """
        ),
        {"tenant_id": tenant_id, "name": cleaned},
    ).fetchone()
    if existing is not None:
        return existing.id
    ref_id = uuid4()
    display_id = _next_id(connection, tenant_id, kind="credential")
    connection.execute(
        text(
            """
            INSERT INTO integration.credential_refs (
                id, tenant_id, display_id, name,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :name,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": ref_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "name": cleaned,
            "actor_id": actor_id,
        },
    )
    return ref_id


def create_connector(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    platform = str(payload.get("platform") or "").strip()
    mode = str(payload.get("mode") or "mock").strip()
    if platform not in PLATFORMS:
        raise ConnectorValidationError("platform is not a supported connector family")
    if mode not in MODES:
        raise ConnectorValidationError("mode must be mock or live_read")
    capabilities = payload.get("capability_document")
    if capabilities is None:
        capabilities = mock_capability_document()
    if not isinstance(capabilities, dict):
        raise ConnectorValidationError("capability_document must be an object")
    actor_id = _actor_id(connection, actor)
    cred_name = payload.get("credential_ref")
    cred_id = None
    if cred_name:
        cred_id = _bind_credential_ref(
            connection, tenant_id=tenant_id, actor_id=actor_id, name=str(cred_name)
        )
    connector_id = uuid4()
    display_id = _next_id(connection, tenant_id, kind="connector")
    enabled = payload.get("enabled", True)
    connection.execute(
        text(
            """
            INSERT INTO integration.connectors (
                id, tenant_id, display_id, platform, mode, enabled,
                capability_document, credential_ref_id,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :platform, :mode, :enabled,
                CAST(:capabilities AS jsonb), :credential_ref_id,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": connector_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "platform": platform,
            "mode": mode,
            "enabled": bool(enabled),
            "capabilities": json.dumps(capabilities),
            "credential_ref_id": cred_id,
            "actor_id": actor_id,
        },
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO integration.connector_idempotency_keys (
                    tenant_id, key, connector_id, created_at
                )
                VALUES (:tenant_id, :key, :connector_id, now())
                """
            ),
            {
                "tenant_id": tenant_id,
                "key": idempotency_key,
                "connector_id": connector_id,
            },
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="connector.registered",
        resource_type="integration.connectors",
        resource_id=str(connector_id),
        correlation_id=correlation_id,
        summary=f"{display_id} platform={platform} mode={mode}",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=CONNECTOR_REGISTERED,
            aggregate_id=connector_id,
            correlation_id=correlation_id,
            payload={"display_id": display_id, "platform": platform, "mode": mode},
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    loaded = get_connector(connection, tenant_id, connector_id)
    assert loaded is not None
    return loaded


def create_target(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    target_id = str(payload.get("target_id") or "").strip()
    if not target_id:
        raise ConnectorValidationError("target_id is required")
    environment = str(payload.get("environment") or LAB_ENVIRONMENT).strip()
    if environment != LAB_ENVIRONMENT:
        raise ConnectorValidationError("environment must be lab")
    try:
        connector_id = UUID(str(payload.get("connector_id") or ""))
    except ValueError as exc:
        raise ConnectorValidationError("connector_id must be a UUID") from exc
    connector = get_connector(connection, tenant_id, connector_id)
    if connector is None:
        raise ConnectorValidationError("connector was not found")
    platform = str(payload.get("platform") or connector["platform"]).strip()
    if platform != connector["platform"]:
        raise ConnectorValidationError("target platform must match the connector")
    if platform not in PLATFORMS:
        raise ConnectorValidationError("platform is not a supported connector family")
    labels = payload.get("labels") or {}
    if not isinstance(labels, dict):
        raise ConnectorValidationError("labels must be an object")
    ci_raw = payload.get("configuration_item_id")
    ci_id = None
    if ci_raw:
        try:
            ci_id = UUID(str(ci_raw))
        except ValueError as exc:
            raise ConnectorValidationError("configuration_item_id must be a UUID") from exc
    actor_id = _actor_id(connection, actor)
    row_id = uuid4()
    display_id = _next_id(connection, tenant_id, kind="target")
    connection.execute(
        text(
            """
            INSERT INTO integration.targets (
                id, tenant_id, display_id, target_id, platform, environment,
                connector_id, configuration_item_id, labels,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :target_id, :platform, :environment,
                :connector_id, :configuration_item_id, CAST(:labels AS jsonb),
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": row_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "target_id": target_id,
            "platform": platform,
            "environment": environment,
            "connector_id": connector_id,
            "configuration_item_id": ci_id,
            "labels": json.dumps(labels),
            "actor_id": actor_id,
        },
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO integration.target_idempotency_keys (
                    tenant_id, key, target_id, created_at
                )
                VALUES (:tenant_id, :key, :target_id, now())
                """
            ),
            {"tenant_id": tenant_id, "key": idempotency_key, "target_id": row_id},
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="target.registered",
        resource_type="integration.targets",
        resource_id=str(row_id),
        correlation_id=correlation_id,
        summary=f"{display_id} target_id={target_id}",
        created_by=actor_id,
    )
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=TARGET_REGISTERED,
            aggregate_id=row_id,
            correlation_id=correlation_id,
            payload={"display_id": display_id, "target_id": target_id},
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc
    loaded = get_target(connection, tenant_id, row_id)
    assert loaded is not None
    return loaded


def _diagnostics_payload(diagnostics: Any, *, record_version: int) -> dict[str, Any]:
    return {
        "target_id": diagnostics.target_id,
        "status": diagnostics.status,
        "memory_bytes": diagnostics.memory_bytes,
        "events": [dict(item) for item in diagnostics.events],
        "mutated": bool(diagnostics.mutated),
        "record_version": record_version,
    }


def test_connection(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    connector_id: UUID,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    connector = get_connector(connection, tenant_id, connector_id)
    if connector is None:
        return {}
    credential = None
    if connector["mode"] == "live_read":
        _require_live_read_policy(connection, tenant_id)
        credential = _resolve_credential(connector)
    adapter = _adapter(
        platform=connector["platform"],
        mode=connector["mode"],
        credential=credential,
    )
    try:
        ok = bool(adapter.test_connection())
    except Exception as exc:
        mapped = _map_adapter_error(exc)
        if mapped is exc:
            raise
        raise mapped from exc
    actor_id = _actor_id(connection, actor)
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="connector.test_connection",
        resource_type="integration.connectors",
        resource_id=str(connector_id),
        correlation_id=correlation_id,
        summary=f"{connector['display_id']} ok={ok}",
        created_by=actor_id,
    )
    return {
        "ok": ok,
        "mutated": False,
        "connector_id": connector["id"],
        "record_version": connector["record_version"],
    }


def collect_listed_diagnostics(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    target_uuid: UUID,
    correlation_id: UUID | None,
) -> dict[str, Any] | None:
    _require_actor(actor)
    target = get_target(connection, tenant_id, target_uuid)
    if target is None:
        return None
    connector = get_connector(connection, tenant_id, UUID(target["connector_id"]))
    if connector is None:
        raise TargetNotAllowedError("target is not in the authorized lab inventory")
    return _run_diagnostics(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        connector=connector,
        target_id=target["target_id"],
        environment=target["environment"],
        record_version=int(target["record_version"]),
        labels=target.get("labels") or {},
        correlation_id=correlation_id,
    )


def collect_inventory_diagnostics(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    connector_id: UUID,
    target_id: str,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    _require_actor(actor)
    connector = get_connector(connection, tenant_id, connector_id)
    if connector is None:
        raise ConnectorValidationError("connector was not found")
    cleaned = (target_id or "").strip()
    if not cleaned:
        raise ConnectorValidationError("target_id is required")
    row = connection.execute(
        text(
            """
            SELECT id, environment, record_version, labels FROM integration.targets
            WHERE tenant_id = :tenant_id AND connector_id = :connector_id
              AND target_id = :target_id
            """
        ),
        {"tenant_id": tenant_id, "connector_id": connector_id, "target_id": cleaned},
    ).fetchone()
    if row is None:
        raise TargetNotAllowedError("target is not in the authorized lab inventory")
    return _run_diagnostics(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        connector=connector,
        target_id=cleaned,
        environment=row.environment,
        record_version=int(row.record_version),
        labels=_load(row.labels),
        correlation_id=correlation_id,
    )


def _map_adapter_error(exc: Exception) -> Exception:
    _ensure_sdk_path()
    from _sdk.contract import (
        CapabilityUnsupportedError,
        ExecutionDisabledError,
        TargetNotFoundError,
    )
    from _sdk.contract import (
        ConnectorUnavailableError as SdkUnavailable,
    )
    from _sdk.live import HostNotAllowedError

    if isinstance(exc, TargetNotFoundError):
        return ConnectorTargetMissingError(str(exc))
    if isinstance(exc, HostNotAllowedError):
        return TargetNotAllowedError(str(exc))
    if isinstance(exc, CapabilityUnsupportedError):
        return ConnectorCapabilityError(str(exc))
    if isinstance(exc, ExecutionDisabledError):
        return ConnectorCapabilityError(str(exc))
    if isinstance(exc, SdkUnavailable):
        return ConnectorUnavailableError(str(exc))
    return exc


def _run_diagnostics(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    connector: dict[str, Any],
    target_id: str,
    environment: str,
    record_version: int,
    labels: Any,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    if environment != LAB_ENVIRONMENT:
        raise TargetNotAllowedError("environment must be lab")
    credential = None
    host = None
    if connector["mode"] == "live_read":
        _require_live_read_policy(connection, tenant_id)
        credential = _resolve_credential(connector)
        host = _live_read_host(labels)
    adapter = _adapter(
        platform=connector["platform"],
        mode=connector["mode"],
        credential=credential,
    )
    _ensure_sdk_path()
    from _sdk.contract import TargetRef

    target = TargetRef(
        target_id=target_id,
        environment=environment,
        tenant_id=str(tenant_id),
        platform=connector["platform"],
        host=host,
    )
    try:
        diagnostics = adapter.collect_diagnostics(target)
    except Exception as exc:
        mapped = _map_adapter_error(exc)
        if mapped is exc:
            raise
        raise mapped from exc
    actor_id = _actor_id(connection, actor)
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="connector.diagnostics",
        resource_type="integration.targets",
        resource_id=target_id,
        correlation_id=correlation_id,
        summary=f"diagnostics target_id={target_id} mutated={diagnostics.mutated}",
        created_by=actor_id,
    )
    payload = _diagnostics_payload(diagnostics, record_version=record_version)
    payload["connector_id"] = connector["id"]
    return payload
