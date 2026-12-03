"""Tenant-scoped invocation log. Writes share a transaction with audit and outbox."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.ai.provider import agent_version, complete, model_for
from itsm_api.modules.ai.types import (
    DEFAULT_BUDGET_TOKENS,
    DEFAULT_PROVIDER,
    MAX_EVIDENCE_IDS,
    MAX_RETRY_ATTEMPTS,
    PROMPT_TEXT,
    START_AGENTS,
    AiValidationError,
    ProviderOutageError,
    estimate_tokens,
    input_digest,
    input_schema,
    mock_mode,
    output_schema,
    parse_agent_input,
    parse_agent_output,
)
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.outbox.service import enqueue

RECORDED_TYPE = "ai.invocation_recorded"

_INV_SELECT = """
    SELECT id, tenant_id, display_id, provider, model, provider_kind,
           prompt_revision_id, agent, agent_version, evidence_ids,
           token_prompt, token_completion, cost_micros, schema_valid,
           status, input_digest, output, error_detail,
           created_at, created_by, updated_at, updated_by, record_version
    FROM ai.invocations
"""

_CATALOG_PROVIDERS = (
    ("mock", "mock", True, "lab"),
    ("openai", "openai", False, "us"),
    ("anthropic", "anthropic", False, "us"),
    ("gemini", "gemini", False, "us"),
    ("ollama_compat", "ollama_compat", False, "lab"),
)


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def _next_id(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO ai.display_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = ai.display_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"AI-{int(row.last_value):07d}"


def _dump(value: Any) -> str:
    return json.dumps(value if value is not None else {})


def _load(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        return json.loads(value)
    return value


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def invocation_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "provider": row.provider,
        "model": row.model,
        "provider_kind": row.provider_kind,
        "prompt_revision_id": str(row.prompt_revision_id),
        "agent": row.agent,
        "agent_version": row.agent_version,
        "evidence_ids": _load(row.evidence_ids) or [],
        "token_prompt": int(row.token_prompt),
        "token_completion": int(row.token_completion),
        "cost_micros": int(row.cost_micros),
        "schema_valid": bool(row.schema_valid),
        "status": row.status,
        "input_digest": row.input_digest,
        "output": _load(row.output),
        "error_detail": row.error_detail,
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def get_invocation(
    connection: Connection, tenant_id: UUID, invocation_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_INV_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": invocation_id},
    ).fetchone()
    return invocation_payload(row) if row else None


def list_invocations(
    connection: Connection, tenant_id: UUID, *, after: UUID | None, limit: int
) -> list[Any]:
    clauses = ["tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id, "limit": limit}
    if after is not None:
        clauses.append("id > :after")
        params["after"] = after
    sql = (
        _INV_SELECT
        + " WHERE "
        + " AND ".join(clauses)
        + " ORDER BY id ASC LIMIT :limit"
    )
    return list(connection.execute(text(sql), params).fetchall())


def find_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            "SELECT invocation_id FROM ai.idempotency_keys "
            "WHERE tenant_id = :tenant_id AND key = :key"
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None or row.invocation_id is None:
        return None
    return get_invocation(connection, tenant_id, row.invocation_id)


def ensure_catalog(connection: Connection, tenant_id: UUID, actor_id: UUID) -> None:
    for name, kind, enabled, residency in _CATALOG_PROVIDERS:
        connection.execute(
            text(
                """
                INSERT INTO ai.providers (
                    id, tenant_id, display_id, name, kind, residency, enabled,
                    max_tokens, max_cost_micros,
                    created_at, created_by, updated_at, updated_by, record_version
                )
                VALUES (
                    :id, :tenant_id, :display_id, :name, :kind, :residency, :enabled,
                    :max_tokens, 0,
                    now(), :actor_id, now(), :actor_id, 1
                )
                ON CONFLICT (tenant_id, name) DO NOTHING
                """
            ),
            {
                "id": uuid4(),
                "tenant_id": tenant_id,
                "display_id": f"prv-{name}",
                "name": name,
                "kind": kind,
                "residency": residency,
                "enabled": enabled,
                "max_tokens": DEFAULT_BUDGET_TOKENS,
                "actor_id": actor_id,
            },
        )
    schema_out = _dump(output_schema())
    for agent in START_AGENTS:
        connection.execute(
            text(
                """
                INSERT INTO ai.prompt_revisions (
                    id, tenant_id, display_id, agent_role, version, prompt_text,
                    input_schema, output_schema,
                    created_at, created_by, updated_at, updated_by, record_version
                )
                VALUES (
                    :id, :tenant_id, :display_id, :agent_role, 1, :prompt_text,
                    CAST(:input_schema AS jsonb), CAST(:output_schema AS jsonb),
                    now(), :actor_id, now(), :actor_id, 1
                )
                ON CONFLICT (tenant_id, agent_role, version) DO NOTHING
                """
            ),
            {
                "id": uuid4(),
                "tenant_id": tenant_id,
                "display_id": f"prompt-{agent}-v1",
                "agent_role": agent,
                "prompt_text": PROMPT_TEXT[agent],
                "input_schema": _dump(input_schema(agent)),
                "output_schema": schema_out,
                "actor_id": actor_id,
            },
        )


def _provider_row(connection: Connection, tenant_id: UUID, name: str) -> Any | None:
    return connection.execute(
        text(
            """
            SELECT id, name, kind, residency, enabled, max_tokens, max_cost_micros
            FROM ai.providers
            WHERE tenant_id = :tenant_id AND name = :name
            """
        ),
        {"tenant_id": tenant_id, "name": name},
    ).fetchone()


def _prompt_row(connection: Connection, tenant_id: UUID, agent: str) -> Any:
    row = connection.execute(
        text(
            """
            SELECT id, version FROM ai.prompt_revisions
            WHERE tenant_id = :tenant_id AND agent_role = :agent
            ORDER BY version DESC
            LIMIT 1
            """
        ),
        {"tenant_id": tenant_id, "agent": agent},
    ).fetchone()
    if row is None:
        raise AiValidationError(f"no prompt revision for agent {agent}")
    return row


def _evidence_ids(raw: Any) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise AiValidationError("evidence_ids must be an array of UUID strings")
    if len(raw) > MAX_EVIDENCE_IDS:
        raise AiValidationError(f"evidence_ids cannot exceed {MAX_EVIDENCE_IDS}")
    ids: list[str] = []
    for item in raw:
        try:
            ids.append(str(UUID(str(item))))
        except (ValueError, TypeError) as exc:
            raise AiValidationError("evidence_ids must be UUID strings") from exc
    return ids


def _budget_tokens(body: dict[str, Any], provider_max: int) -> int:
    raw = body.get("budget_tokens", provider_max)
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise AiValidationError("budget_tokens must be an integer") from exc
    if value < 1:
        raise AiValidationError("budget_tokens must be at least 1")
    return min(value, provider_max)


def _insert_invocation(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    actor_id: UUID,
    display_id: str,
    invocation_id: UUID,
    provider: Any,
    prompt: Any,
    agent: str,
    evidence_ids: list[str],
    digest: str,
    status: str,
    schema_valid: bool,
    output: dict[str, Any] | None,
    token_prompt: int,
    token_completion: int,
    error_detail: str | None,
    idempotency_key: str,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    connection.execute(
        text(
            """
            INSERT INTO ai.invocations (
                id, tenant_id, display_id, provider, model, provider_kind,
                prompt_revision_id, agent, agent_version, evidence_ids,
                token_prompt, token_completion, cost_micros, schema_valid,
                status, input_digest, output, error_detail,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :provider, :model, :kind,
                :prompt_revision_id, :agent, :agent_version,
                CAST(:evidence_ids AS jsonb),
                :token_prompt, :token_completion, 0, :schema_valid,
                :status, :input_digest, CAST(:output AS jsonb), :error_detail,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": invocation_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "provider": provider.name,
            "model": model_for(provider.kind),
            "kind": provider.kind,
            "prompt_revision_id": prompt.id,
            "agent": agent,
            "agent_version": agent_version(),
            "evidence_ids": _dump(evidence_ids),
            "token_prompt": token_prompt,
            "token_completion": token_completion,
            "schema_valid": schema_valid,
            "status": status,
            "input_digest": digest,
            "output": _dump(output) if output is not None else None,
            "error_detail": error_detail,
            "actor_id": actor_id,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO ai.idempotency_keys (
                tenant_id, key, invocation_id, created_at
            )
            VALUES (:tenant_id, :key, :invocation_id, now())
            """
        ),
        {
            "tenant_id": tenant_id,
            "key": idempotency_key,
            "invocation_id": invocation_id,
        },
    )
    record_event(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="ai.invocation_recorded",
        resource_type="ai.invocations",
        resource_id=str(invocation_id),
        correlation_id=correlation_id,
        summary=f"Recorded {display_id} status={status}",
        created_by=actor_id,
    )
    enqueue(
        connection,
        tenant_id=tenant_id,
        event_type=RECORDED_TYPE,
        aggregate_id=invocation_id,
        correlation_id=correlation_id,
        payload={
            "display_id": display_id,
            "agent": agent,
            "status": status,
            "schema_valid": schema_valid,
        },
        created_by=actor_id,
    )
    created = get_invocation(connection, tenant_id, invocation_id)
    assert created is not None
    return created


def create_invocation(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    body = dict(body)
    body.pop("tenant_id", None)
    agent = str(body.get("agent") or "").strip()
    if agent not in START_AGENTS:
        raise AiValidationError(f"agent must be one of {', '.join(START_AGENTS)}")
    parsed = parse_agent_input(agent, body.get("input"))
    evidence_ids = _evidence_ids(body.get("evidence_ids"))
    provider_name = str(body.get("provider") or DEFAULT_PROVIDER).strip() or DEFAULT_PROVIDER
    actor_id = _actor_id(connection, actor)
    ensure_catalog(connection, tenant_id, actor_id)
    provider = _provider_row(connection, tenant_id, provider_name)
    if provider is None:
        raise AiValidationError(f"unknown provider {provider_name}")
    prompt = _prompt_row(connection, tenant_id, agent)
    digest = input_digest(parsed)
    prompt_tokens = estimate_tokens(parsed)
    budget = _budget_tokens(body, int(provider.max_tokens))
    display_id = _next_id(connection, tenant_id)
    invocation_id = uuid4()

    if mock_mode() == "budget" or prompt_tokens > budget:
        return _insert_invocation(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            actor_id=actor_id,
            display_id=display_id,
            invocation_id=invocation_id,
            provider=provider,
            prompt=prompt,
            agent=agent,
            evidence_ids=evidence_ids,
            digest=digest,
            status="budget_exhausted",
            schema_valid=False,
            output=None,
            token_prompt=prompt_tokens,
            token_completion=0,
            error_detail="token budget exhausted; no retry",
            idempotency_key=idempotency_key,
            correlation_id=correlation_id,
        )

    raw_output: dict[str, Any] | None = None
    error_detail: str | None = None
    status = "ok"
    schema_valid = False
    last_exc: ProviderOutageError | None = None
    for _attempt in range(MAX_RETRY_ATTEMPTS):
        try:
            raw_output = complete(
                kind=provider.kind,
                enabled=bool(provider.enabled),
                agent=agent,
                payload=parsed,
            )
            last_exc = None
            break
        except ProviderOutageError as exc:
            last_exc = exc
            raw_output = None
    if last_exc is not None:
        return _insert_invocation(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            actor_id=actor_id,
            display_id=display_id,
            invocation_id=invocation_id,
            provider=provider,
            prompt=prompt,
            agent=agent,
            evidence_ids=evidence_ids,
            digest=digest,
            status="provider_outage",
            schema_valid=False,
            output=None,
            token_prompt=prompt_tokens,
            token_completion=0,
            error_detail=str(last_exc),
            idempotency_key=idempotency_key,
            correlation_id=correlation_id,
        )

    parsed_output = parse_agent_output(raw_output)
    if parsed_output is None:
        status = "schema_invalid"
        schema_valid = False
        error_detail = "model JSON failed AgentOutput schema; not treated as fact"
        stored_output = raw_output if isinstance(raw_output, dict) else None
    else:
        status = "ok"
        schema_valid = True
        stored_output = parsed_output.model_dump()
        error_detail = None

    completion_tokens = estimate_tokens(stored_output) if stored_output else 0
    return _insert_invocation(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        actor_id=actor_id,
        display_id=display_id,
        invocation_id=invocation_id,
        provider=provider,
        prompt=prompt,
        agent=agent,
        evidence_ids=evidence_ids,
        digest=digest,
        status=status,
        schema_valid=schema_valid,
        output=stored_output,
        token_prompt=prompt_tokens,
        token_completion=completion_tokens,
        error_detail=error_detail,
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
    )
