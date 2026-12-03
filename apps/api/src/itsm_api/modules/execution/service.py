"""Gated execution writes share a transaction with audit and outbox."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.approval.service import refresh_decision
from itsm_api.modules.approval.types import ACTION_AUTHORIZE, canonical_parameter_digest
from itsm_api.modules.audit.service import AuditWriteError, record_event
from itsm_api.modules.execution.runner import lab_targets, run_lab, runner_available
from itsm_api.modules.execution.types import (
    COMPLETED,
    EXECUTE_CAPABILITY,
    FAILED,
    IMPLEMENTED_RISKS,
    LAB_ENVIRONMENT,
    READ_CAPABILITIES,
    REQUESTED,
    STARTED,
    ApprovalExpiredError,
    ApprovalInvalidatedError,
    ApprovalMissingError,
    ArtifactMismatchError,
    AuditUnavailableError,
    ExecuteAutomaticallyError,
    ExecutionValidationError,
    IdentityUnavailableError,
    ParameterMismatchError,
    PolicyDeniedError,
    PolicyUnavailableError,
    RejectedSolutionError,
    RiskDeniedError,
    RunnerUnavailableError,
    SelfExecutionError,
    TargetMismatchError,
    TargetNotAllowedError,
    now_utc,
)
from itsm_api.modules.execution.validate import list_validations
from itsm_api.modules.incidents.service import get_incident
from itsm_api.modules.outbox.service import OutboxWriteError, enqueue
from itsm_api.modules.policy.service import evaluate_policy
from itsm_api.modules.policy.types import (
    PolicyUnavailableError as PolicyRowsMissing,
)
from itsm_api.modules.policy.types import (
    PolicyValidationError,
)

_SELECT = """
    SELECT e.id, e.tenant_id, e.display_id, e.package_id, e.revision_id,
           e.approval_id, e.incident_id, e.capability, e.target_id, e.environment,
           e.parameter_digest, e.artifact_sha256, e.policy_version, e.risk,
           e.state, e.evidence, e.error_code, e.executor_subject,
           e.created_at, e.updated_at, e.record_version
    FROM automation.executions e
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


def _uuid(raw: Any, name: str, *, required: bool = False) -> UUID | None:
    if raw in (None, ""):
        if required:
            raise ExecutionValidationError(f"{name} is required")
        return None
    try:
        return UUID(str(raw))
    except (ValueError, TypeError) as exc:
        raise ExecutionValidationError(f"{name} must be a UUID") from exc


def _next_id(connection: Connection, tenant_id: UUID) -> str:
    row = connection.execute(
        text(
            """
            INSERT INTO automation.execution_counters (tenant_id, last_value)
            VALUES (:tenant_id, 1)
            ON CONFLICT (tenant_id) DO UPDATE
            SET last_value = automation.execution_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"tenant_id": tenant_id},
    ).fetchone()
    assert row is not None
    return f"EXE-{int(row.last_value):07d}"


def _audit_or_unavailable(**kwargs: Any) -> None:
    try:
        record_event(**kwargs)
    except (AuditWriteError, OutboxWriteError) as exc:
        raise AuditUnavailableError("audit insert failed") from exc


def _emit(
    connection: Connection,
    *,
    tenant_id: UUID,
    event_type: str,
    execution_id: UUID,
    actor_id: UUID,
    correlation_id: UUID | None,
    payload: dict[str, Any],
) -> None:
    try:
        enqueue(
            connection,
            tenant_id=tenant_id,
            event_type=event_type,
            aggregate_id=execution_id,
            correlation_id=correlation_id,
            payload=payload,
            created_by=actor_id,
        )
    except OutboxWriteError as exc:
        raise AuditUnavailableError("outbox insert failed") from exc


def execution_payload(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "display_id": row.display_id,
        "tenant_id": str(row.tenant_id),
        "package_id": str(row.package_id),
        "revision_id": str(row.revision_id),
        "approval_id": str(row.approval_id),
        "incident_id": str(row.incident_id) if row.incident_id else None,
        "capability": row.capability,
        "target_id": row.target_id,
        "environment": row.environment,
        "parameter_digest": row.parameter_digest,
        "artifact_sha256": row.artifact_sha256,
        "policy_version": int(row.policy_version),
        "risk": row.risk,
        "state": row.state,
        "evidence": _load(row.evidence) or {},
        "error_code": row.error_code,
        "executor_subject": getattr(row, "executor_subject", None) or None,
        "validations": [],
        "record_version": int(row.record_version),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def get_execution(
    connection: Connection, tenant_id: UUID, execution_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(_SELECT + " WHERE e.tenant_id = :tenant_id AND e.id = :id"),
        {"tenant_id": tenant_id, "id": execution_id},
    ).fetchone()
    if row is None:
        return None
    payload = execution_payload(row)
    payload["validations"] = list_validations(connection, tenant_id, execution_id)
    return payload


def find_idempotency(
    connection: Connection, tenant_id: UUID, key: str
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT execution_id FROM automation.execution_idempotency_keys
            WHERE tenant_id = :tenant_id AND key = :key
            """
        ),
        {"tenant_id": tenant_id, "key": key},
    ).fetchone()
    if row is None:
        return None
    return get_execution(connection, tenant_id, row.execution_id)


def _load_package(
    connection: Connection, tenant_id: UUID, package_id: UUID, revision_id: UUID
) -> Any:
    row = connection.execute(
        text(
            """
            SELECT p.id, p.created_by, p.current_revision_id, r.id AS revision_id,
                   r.digest_sha256, r.risk, r.allowed_capabilities, r.allowed_environments,
                   r.files
            FROM automation.packages p
            JOIN automation.revisions r
              ON r.tenant_id = p.tenant_id AND r.id = :revision_id
             AND r.package_id = p.id
            WHERE p.tenant_id = :tenant_id AND p.id = :id
            """
        ),
        {"tenant_id": tenant_id, "id": package_id, "revision_id": revision_id},
    ).fetchone()
    if row is None:
        raise ExecutionValidationError("package or revision was not found")
    return row


def _has_isolated_tests(files: Any) -> bool:
    payload = files if isinstance(files, dict) else _load(files)
    if not isinstance(payload, dict):
        return False
    return any(
        str(path).startswith("tests/") and str(content).strip()
        for path, content in payload.items()
    )


def create_execution(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    body: dict[str, Any],
    idempotency_key: str | None,
    correlation_id: UUID | None,
) -> dict[str, Any]:
    if not (actor or "").strip():
        raise IdentityUnavailableError("identity context is missing")
    if body.get("execute_automatically") is True:
        raise ExecuteAutomaticallyError("execute_automatically is never authorization")
    approval_id = _uuid(body.get("approval_id"), "approval_id", required=True)
    assert approval_id is not None
    observed_target = str(body.get("target_id") or "").strip()
    if not observed_target:
        raise ExecutionValidationError("target_id is required")
    environment = str(body.get("environment") or LAB_ENVIRONMENT).strip()
    if environment != LAB_ENVIRONMENT:
        raise TargetMismatchError("environment must be lab")
    parameters = body.get("parameters") if isinstance(body.get("parameters"), dict) else {}
    requested_digest = str(body.get("parameter_digest") or "").strip().lower()
    if requested_digest:
        parameter_digest = requested_digest
    else:
        parameter_digest = canonical_parameter_digest(parameters)
    incident_id = _uuid(body.get("incident_id"), "incident_id")
    actor_id = _actor_id(connection, actor)

    decision = refresh_decision(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        decision_id=approval_id,
        observed={
            "parameter_digest": parameter_digest,
            "target_id": observed_target,
            "environment": environment,
        },
        correlation_id=correlation_id,
    )
    if decision is None:
        raise ApprovalMissingError("execution authorization was not found")
    if decision["action"] != ACTION_AUTHORIZE:
        raise ApprovalInvalidatedError("denied decisions cannot execute")
    if decision["status"] == "invalidated":
        reasons = {item.get("reason") for item in decision.get("invalidations") or []}
        if "artifact_digest_mismatch" in reasons:
            raise ArtifactMismatchError("artifact digest no longer matches the bound revision")
        if "parameter_digest_mismatch" in reasons:
            raise ParameterMismatchError("parameter digest does not match the bound approval")
        if "target_mismatch" in reasons:
            raise TargetMismatchError("target_id does not match the bound approval")
        raise ApprovalInvalidatedError("execution authorization was invalidated")
    if decision["status"] == "expired":
        raise ApprovalExpiredError("execution authorization has expired")
    expires_at = decision.get("expires_at")
    if expires_at:
        parsed = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        if parsed <= now_utc():
            raise ApprovalExpiredError("execution authorization has expired")

    package_id = _uuid(decision["package_id"], "package_id", required=True)
    revision_id = _uuid(decision["revision_id"], "revision_id", required=True)
    assert package_id is not None and revision_id is not None
    package = _load_package(connection, tenant_id, package_id, revision_id)
    live = str(package.digest_sha256).lower()
    bound_artifact = str(decision["artifact_sha256"]).lower()
    if live != bound_artifact:
        raise ArtifactMismatchError("artifact digest no longer matches the bound revision")
    if parameter_digest != str(decision["parameter_digest"]).lower():
        raise ParameterMismatchError("parameter digest does not match the bound approval")
    if observed_target != str(decision["target_id"]):
        raise TargetMismatchError("target_id does not match the bound approval")
    if str(decision["environment"]) != LAB_ENVIRONMENT:
        raise TargetMismatchError("environment must be lab")

    risk = str(package.risk or "")
    if risk not in IMPLEMENTED_RISKS:
        raise RiskDeniedError(f"risk {risk} is denied")
    allowed = lab_targets()
    if allowed.get(observed_target) != risk:
        raise TargetNotAllowedError("target is not a predefined lab fixture for this risk")

    if actor in {decision["author_subject"], decision["reviewer_subject"]}:
        raise SelfExecutionError("author and reviewer cannot execute")
    if actor_id == package.created_by:
        raise SelfExecutionError("author and reviewer cannot execute")

    if decision.get("solution_id"):
        solution = connection.execute(
            text(
                """
                SELECT state FROM knowledge.solutions
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {"tenant_id": tenant_id, "id": decision["solution_id"]},
        ).fetchone()
        if solution is not None and solution.state == "rejected":
            raise RejectedSolutionError("rejected solutions cannot execute")

    capability = str(body.get("capability") or "").strip()
    if not capability:
        capability = "collect_diagnostics" if risk == "R0" else EXECUTE_CAPABILITY
    if risk == "R0" and capability not in READ_CAPABILITIES:
        raise TargetNotAllowedError("R0 executions are read-only diagnostics")
    if risk == "R1" and capability != EXECUTE_CAPABILITY:
        raise ExecutionValidationError("R1 executions require execute_approved_action")

    isolated = _has_isolated_tests(package.files)
    change_state = None
    if decision.get("change_id"):
        change = connection.execute(
            text(
                """
                SELECT state FROM change.changes
                WHERE tenant_id = :tenant_id AND id = :id
                """
            ),
            {"tenant_id": tenant_id, "id": decision["change_id"]},
        ).fetchone()
        change_state = str(change.state) if change is not None else None

    policy_capability = (
        capability if capability in READ_CAPABILITIES else "collect_diagnostics"
    )
    try:
        result = evaluate_policy(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            body={
                "artifact_digest": live,
                "parameter_digest": parameter_digest,
                "target_id": observed_target,
                "environment": environment,
                "risk": risk,
                "capability": policy_capability,
                "policy_version": decision["policy_version"],
                "policy_id": decision.get("policy_id"),
                "change_state": change_state,
                "isolated_tests_recorded": isolated,
                "approval_present": True,
                "approval_expired": False,
                "execute_automatically": False,
            },
            correlation_id=correlation_id,
        )
    except PolicyRowsMissing as exc:
        raise PolicyUnavailableError("no bound policy revision for this tenant") from exc
    except PolicyValidationError as exc:
        raise ExecutionValidationError(str(exc)) from exc
    if result.decision != "allow":
        raise PolicyDeniedError("; ".join(result.reasons) or "policy denied")

    if incident_id is not None:
        incident = get_incident(connection, tenant_id, incident_id)
        if incident is None:
            raise ExecutionValidationError("incident was not found")

    if not runner_available():
        raise RunnerUnavailableError("isolated lab runner is unavailable")

    execution_id = uuid4()
    display_id = _next_id(connection, tenant_id)
    connection.execute(
        text(
            """
            INSERT INTO automation.executions (
                id, tenant_id, display_id, package_id, revision_id, approval_id,
                incident_id, capability, target_id, environment, parameter_digest,
                artifact_sha256, policy_version, risk, state, evidence, error_code,
                executor_subject,
                created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :package_id, :revision_id, :approval_id,
                :incident_id, :capability, :target_id, :environment, :parameter_digest,
                :artifact_sha256, :policy_version, :risk, 'started', '{}'::jsonb, NULL,
                :executor_subject,
                now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": execution_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "package_id": package_id,
            "revision_id": revision_id,
            "approval_id": approval_id,
            "incident_id": incident_id,
            "capability": capability,
            "target_id": observed_target,
            "environment": environment,
            "parameter_digest": parameter_digest,
            "artifact_sha256": live,
            "policy_version": int(decision["policy_version"]),
            "risk": risk,
            "executor_subject": actor,
            "actor_id": actor_id,
        },
    )
    if idempotency_key:
        connection.execute(
            text(
                """
                INSERT INTO automation.execution_idempotency_keys (
                    tenant_id, key, execution_id, created_at
                )
                VALUES (:tenant_id, :key, :execution_id, now())
                """
            ),
            {
                "tenant_id": tenant_id,
                "key": idempotency_key,
                "execution_id": execution_id,
            },
        )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action="execution.started",
        resource_type="automation.executions",
        resource_id=str(execution_id),
        correlation_id=correlation_id,
        summary=f"Started {display_id} target={observed_target}",
        created_by=actor_id,
    )
    _emit(
        connection,
        tenant_id=tenant_id,
        event_type=REQUESTED,
        execution_id=execution_id,
        actor_id=actor_id,
        correlation_id=correlation_id,
        payload={"display_id": display_id, "state": "queued"},
    )
    _emit(
        connection,
        tenant_id=tenant_id,
        event_type=STARTED,
        execution_id=execution_id,
        actor_id=actor_id,
        correlation_id=correlation_id,
        payload={"display_id": display_id, "state": "started"},
    )

    try:
        evidence = run_lab(
            tenant_id=tenant_id,
            risk=risk,
            target_id=observed_target,
            capability=capability,
            parameters=parameters,
        )
        state = "completed"
        error_code = None
        event_type = COMPLETED
        audit_action = "execution.completed"
    except Exception as exc:
        evidence = {"error": str(exc)}
        state = "failed"
        error_code = getattr(exc, "code", "execution_failed")
        event_type = FAILED
        audit_action = "execution.failed"

    connection.execute(
        text(
            """
            UPDATE automation.executions
            SET state = :state, evidence = CAST(:evidence AS jsonb),
                error_code = :error_code, updated_at = now(),
                updated_by = :actor_id, record_version = record_version + 1
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        {
            "state": state,
            "evidence": json.dumps(evidence),
            "error_code": error_code,
            "actor_id": actor_id,
            "tenant_id": tenant_id,
            "id": execution_id,
        },
    )
    _audit_or_unavailable(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action=audit_action,
        resource_type="automation.executions",
        resource_id=str(execution_id),
        correlation_id=correlation_id,
        summary=f"{display_id} {state}",
        created_by=actor_id,
    )
    _emit(
        connection,
        tenant_id=tenant_id,
        event_type=event_type,
        execution_id=execution_id,
        actor_id=actor_id,
        correlation_id=correlation_id,
        payload={"display_id": display_id, "state": state},
    )
    loaded = get_execution(connection, tenant_id, execution_id)
    assert loaded is not None
    return loaded
