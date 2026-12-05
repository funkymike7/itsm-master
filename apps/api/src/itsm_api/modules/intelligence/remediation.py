"""Bind AUTO_REMEDIATION triage metadata to mocked execute. Never live Execute."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.modules.approval.service import refresh_decision
from itsm_api.modules.approval.types import ACTION_AUTHORIZE, canonical_parameter_digest
from itsm_api.modules.audit.service import record_event
from itsm_api.modules.events.service import get_event
from itsm_api.modules.execution.runner import lab_targets
from itsm_api.modules.execution.service import create_execution, find_idempotency
from itsm_api.modules.execution.types import (
    LAB_ENVIRONMENT,
    ApprovalExpiredError,
    ApprovalInvalidatedError,
    ApprovalMissingError,
    ExecuteAutomaticallyError,
    GateError,
    ParameterMismatchError,
    TargetMismatchError,
    TargetNotAllowedError,
)
from itsm_api.modules.execution.validate import create_validation
from itsm_api.modules.intelligence.common import (
    IntelligenceValidationError,
    actor_id,
    dump_row,
    next_display,
)
from itsm_api.modules.intelligence.flags import require_oi_enabled
from itsm_api.modules.intelligence.types import (
    DEFAULT_MAX_ATTEMPTS,
    EXECUTABLE_AUTO_REMEDIATION,
    HIGH_CONFIDENCE_MIN,
    LAB_R0_TARGET,
)
from itsm_api.tenancy import set_tenant_guc

_SELECT = """
    SELECT id, tenant_id, display_id, event_id, assessment_id, definition_id,
           revision_id, auto_remediation, identification_score, high_confidence,
           executable, status, approval_id, execution_id, validation_id,
           package_id, package_revision_id, target_id, environment,
           parameter_digest, attempt_count, max_attempts, last_error_code,
           evidence, created_at, created_by, updated_at, updated_by, record_version
    FROM intelligence.remediation_suggestions
"""

def suggestion_is_high_confidence(
    *,
    decision: str | None,
    identification_score: float | None,
    auto_remediation: str | None,
) -> bool:
    if decision != "IDENTIFIED":
        return False
    if identification_score is None:
        return False
    if auto_remediation not in EXECUTABLE_AUTO_REMEDIATION:
        return False
    return float(identification_score) >= HIGH_CONFIDENCE_MIN


def suggestion_is_executable(
    *,
    decision: str | None,
    identification_score: float | None,
    auto_remediation: str | None,
) -> bool:
    return suggestion_is_high_confidence(
        decision=decision,
        identification_score=identification_score,
        auto_remediation=auto_remediation,
    )


def suggestion_payload(row: Any) -> dict[str, Any]:
    payload = dump_row(row) if not isinstance(row, dict) else dict(row)
    evidence = payload.get("evidence")
    if isinstance(evidence, str):
        payload["evidence"] = json.loads(evidence)
    payload["child_events_uncleared"] = True
    payload["mocked"] = True
    payload["live_execute"] = False
    return payload


def get_suggestion(
    connection: Connection, tenant_id: UUID, suggestion_id: UUID
) -> dict[str, Any] | None:
    set_tenant_guc(connection, tenant_id)
    row = connection.execute(
        text(_SELECT + " WHERE tenant_id = :tenant_id AND id = :id"),
        {"tenant_id": tenant_id, "id": suggestion_id},
    ).mappings().fetchone()
    return suggestion_payload(row) if row is not None else None


def list_suggestions(
    connection: Connection, tenant_id: UUID, *, event_id: UUID | None = None
) -> list[dict[str, Any]]:
    set_tenant_guc(connection, tenant_id)
    clauses = ["tenant_id = :tenant_id"]
    params: dict[str, Any] = {"tenant_id": tenant_id}
    if event_id is not None:
        clauses.append("event_id = :event_id")
        params["event_id"] = event_id
    rows = connection.execute(
        text(
            _SELECT
            + " WHERE "
            + " AND ".join(clauses)
            + " ORDER BY created_at ASC, display_id ASC"
        ),
        params,
    ).mappings()
    return [suggestion_payload(row) for row in rows]


def list_suggestions_for_event(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> list[dict[str, Any]]:
    return list_suggestions(connection, tenant_id, event_id=event_id)


def _gate(message: str, code: str) -> IntelligenceValidationError:
    return IntelligenceValidationError(message, code=code)


def _record_attempt(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    suggestion_id: UUID,
    kind: str,
    outcome: str,
    execution_id: UUID | None = None,
    validation_id: UUID | None = None,
    error_code: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    aid = actor_id(connection, actor)
    connection.execute(
        text(
            """
            INSERT INTO intelligence.remediation_attempts (
                id, tenant_id, display_id, suggestion_id, kind, outcome,
                execution_id, validation_id, error_code, detail,
                created_at, created_by
            )
            VALUES (
                :id, :tenant_id, :display_id, :suggestion_id, :kind, :outcome,
                :execution_id, :validation_id, :error_code, CAST(:detail AS jsonb),
                now(), :actor_id
            )
            """
        ),
        {
            "id": uuid4(),
            "tenant_id": tenant_id,
            "display_id": next_display(connection, tenant_id, "attempt"),
            "suggestion_id": suggestion_id,
            "kind": kind,
            "outcome": outcome,
            "execution_id": execution_id,
            "validation_id": validation_id,
            "error_code": error_code,
            "detail": json.dumps(detail or {}),
            "actor_id": aid,
        },
    )


def _audit(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    action: str,
    suggestion_id: UUID,
    summary: str,
) -> None:
    record_event(
        connection=connection,
        tenant_id=tenant_id,
        actor=actor,
        action=action,
        resource_type="intelligence.remediation_suggestions",
        resource_id=str(suggestion_id),
        summary=summary,
        created_by=actor_id(connection, actor),
    )


def _latest_assessment(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> dict[str, Any] | None:
    row = connection.execute(
        text(
            """
            SELECT id, event_id, decision, matched_definition_id, matched_revision_id,
                   identification_score, auto_remediation, created_at
            FROM intelligence.assessments
            WHERE tenant_id = :tenant_id AND event_id = :event_id
            ORDER BY created_at DESC, display_id DESC
            LIMIT 1
            """
        ),
        {"tenant_id": tenant_id, "event_id": event_id},
    ).mappings().fetchone()
    return dict(row) if row is not None else None


def _update_suggestion(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    suggestion_id: UUID,
    fields: dict[str, Any],
) -> dict[str, Any]:
    assignments = [
        "updated_at = now()",
        "updated_by = :actor_id",
        "record_version = record_version + 1",
    ]
    params: dict[str, Any] = {
        "tenant_id": tenant_id,
        "id": suggestion_id,
        "actor_id": actor_id(connection, actor),
    }
    for key, value in fields.items():
        if key == "evidence":
            assignments.append("evidence = CAST(:evidence AS jsonb)")
            params["evidence"] = json.dumps(value or {})
            continue
        assignments.append(f"{key} = :{key}")
        params[key] = value
    connection.execute(
        text(
            f"""
            UPDATE intelligence.remediation_suggestions
            SET {", ".join(assignments)}
            WHERE tenant_id = :tenant_id AND id = :id
            """
        ),
        params,
    )
    loaded = get_suggestion(connection, tenant_id, suggestion_id)
    assert loaded is not None
    return loaded


def evaluate_event(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    event_id: UUID,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
) -> dict[str, Any]:
    """Create or refresh a suggestion from the latest identification. Never Execute."""
    require_oi_enabled()
    set_tenant_guc(connection, tenant_id)
    event = get_event(connection, tenant_id, event_id)
    if event is None:
        raise _gate("event was not found", "not_found")
    assessment = _latest_assessment(connection, tenant_id, event_id)
    auto = assessment.get("auto_remediation") if assessment else None
    decision = assessment.get("decision") if assessment else None
    score = assessment.get("identification_score") if assessment else None
    high = suggestion_is_high_confidence(
        decision=decision, identification_score=score, auto_remediation=auto
    )
    executable = suggestion_is_executable(
        decision=decision, identification_score=score, auto_remediation=auto
    )
    if auto == "NO":
        status = "NOT_EVALUATED"
        executable = False
        high = False
    elif executable:
        status = "CANDIDATE"
    else:
        status = "NOT_EVALUATED"
    aid = actor_id(connection, actor)
    existing = connection.execute(
        text(
            """
            SELECT id, status FROM intelligence.remediation_suggestions
            WHERE tenant_id = :tenant_id AND event_id = :event_id
            """
        ),
        {"tenant_id": tenant_id, "event_id": event_id},
    ).mappings().fetchone()
    if existing is not None:
        if existing["status"] in {"EXECUTING", "VERIFYING", "SUCCESS", "ROLLED_BACK"}:
            loaded = get_suggestion(connection, tenant_id, existing["id"])
            assert loaded is not None
            return loaded
        return _update_suggestion(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            suggestion_id=existing["id"],
            fields={
                "assessment_id": assessment["id"] if assessment else None,
                "definition_id": assessment.get("matched_definition_id") if assessment else None,
                "revision_id": assessment.get("matched_revision_id") if assessment else None,
                "auto_remediation": auto,
                "identification_score": score,
                "high_confidence": high,
                "executable": executable,
                "status": status
                if existing["status"] in {"NOT_EVALUATED", "CANDIDATE", "FAILED"}
                else existing["status"],
                "max_attempts": max_attempts,
            },
        )
    suggestion_id = uuid4()
    display_id = next_display(connection, tenant_id, "remediation")
    connection.execute(
        text(
            """
            INSERT INTO intelligence.remediation_suggestions (
                id, tenant_id, display_id, event_id, assessment_id, definition_id,
                revision_id, auto_remediation, identification_score, high_confidence,
                executable, status, environment, attempt_count, max_attempts,
                evidence, created_at, created_by, updated_at, updated_by, record_version
            )
            VALUES (
                :id, :tenant_id, :display_id, :event_id, :assessment_id, :definition_id,
                :revision_id, :auto_remediation, :identification_score, :high_confidence,
                :executable, :status, 'lab', 0, :max_attempts,
                '{}'::jsonb, now(), :actor_id, now(), :actor_id, 1
            )
            """
        ),
        {
            "id": suggestion_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "event_id": event_id,
            "assessment_id": assessment["id"] if assessment else None,
            "definition_id": assessment.get("matched_definition_id") if assessment else None,
            "revision_id": assessment.get("matched_revision_id") if assessment else None,
            "auto_remediation": auto,
            "identification_score": score,
            "high_confidence": high,
            "executable": executable,
            "status": status,
            "max_attempts": max_attempts,
            "actor_id": aid,
        },
    )
    _audit(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.remediation.evaluated",
        suggestion_id=suggestion_id,
        summary=f"{display_id} status={status} auto={auto or 'none'}",
    )
    loaded = get_suggestion(connection, tenant_id, suggestion_id)
    assert loaded is not None
    return loaded


def request_approval(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    suggestion_id: UUID,
) -> dict[str, Any]:
    set_tenant_guc(connection, tenant_id)
    suggestion = get_suggestion(connection, tenant_id, suggestion_id)
    if suggestion is None:
        raise _gate("suggestion was not found", "not_found")
    if not suggestion["executable"]:
        code = (
            "auto_remediation_forbidden"
            if suggestion.get("auto_remediation") == "NO"
            else "confidence_too_low"
        )
        raise _gate("suggestion is not executable without high-confidence REVIEW/CONDITIONAL", code)
    if suggestion["status"] not in {"CANDIDATE", "AWAITING_APPROVAL", "FAILED"}:
        raise _gate("suggestion is not waiting for approval", "not_ready")
    updated = _update_suggestion(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        suggestion_id=suggestion_id,
        fields={"status": "AWAITING_APPROVAL"},
    )
    _audit(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.remediation.approval_requested",
        suggestion_id=suggestion_id,
        summary=f"{suggestion['display_id']} awaiting approval",
    )
    return updated


def _translate_gate(exc: GateError) -> IntelligenceValidationError:
    return _gate(str(exc), getattr(exc, "code", "gates_incomplete"))


def bind_approval(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    suggestion_id: UUID,
    body: dict[str, Any],
) -> dict[str, Any]:
    """Attach a G8 authorization. Does not call mocked execute."""
    set_tenant_guc(connection, tenant_id)
    suggestion = get_suggestion(connection, tenant_id, suggestion_id)
    if suggestion is None:
        raise _gate("suggestion was not found", "not_found")
    if not suggestion["executable"]:
        code = (
            "auto_remediation_forbidden"
            if suggestion.get("auto_remediation") == "NO"
            else "confidence_too_low"
        )
        raise _gate("high confidence is not authorization", code)
    if body.get("execute_automatically") is True:
        raise _gate("execute_automatically is never authorization", "execute_automatically_denied")
    raw_approval = body.get("approval_id")
    if not raw_approval:
        raise _gate("execution authorization was not found", "approval_missing")
    try:
        approval_id = UUID(str(raw_approval))
    except (ValueError, TypeError) as exc:
        raise _gate("approval_id must be a UUID", "invalid_intelligence") from exc
    observed_target = str(body.get("target_id") or suggestion.get("target_id") or LAB_R0_TARGET)
    parameters = body.get("parameters") if isinstance(body.get("parameters"), dict) else {}
    requested_digest = str(body.get("parameter_digest") or "").strip().lower()
    parameter_digest = requested_digest or canonical_parameter_digest(parameters)
    environment = str(body.get("environment") or LAB_ENVIRONMENT).strip()
    if environment != LAB_ENVIRONMENT:
        raise _gate("environment must be lab", "target_not_allowed")
    allowed = lab_targets()
    if observed_target not in allowed:
        _record_attempt(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            suggestion_id=suggestion_id,
            kind="BLOCKED",
            outcome="denied",
            error_code="target_not_allowed",
            detail={"target_id": observed_target},
        )
        raise _gate("target is not a predefined lab fixture", "target_not_allowed")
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
    )
    if decision is None:
        raise _gate("execution authorization was not found", "approval_missing")
    if decision["action"] != ACTION_AUTHORIZE:
        raise _gate("denied decisions cannot execute", "approval_invalidated")
    if decision["status"] == "expired":
        _update_suggestion(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            suggestion_id=suggestion_id,
            fields={"status": "EXPIRED", "last_error_code": "approval_expired"},
        )
        raise _gate("execution authorization has expired", "approval_expired")
    if decision["status"] == "invalidated":
        reasons = {item.get("reason") for item in decision.get("invalidations") or []}
        if "parameter_digest_mismatch" in reasons:
            raise _gate(
                "parameter digest does not match the bound approval",
                "parameter_digest_mismatch",
            )
        if "target_mismatch" in reasons:
            raise _gate("target_id does not match the bound approval", "target_mismatch")
        raise _gate("execution authorization was invalidated", "approval_invalidated")
    package_risk = allowed.get(observed_target)
    if package_risk is None:
        raise _gate("target is not a predefined lab fixture", "target_not_allowed")
    updated = _update_suggestion(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        suggestion_id=suggestion_id,
        fields={
            "status": "APPROVED",
            "approval_id": approval_id,
            "package_id": decision["package_id"],
            "package_revision_id": decision["revision_id"],
            "target_id": observed_target,
            "parameter_digest": parameter_digest,
            "last_error_code": None,
        },
    )
    _audit(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.remediation.bound",
        suggestion_id=suggestion_id,
        summary=f"{suggestion['display_id']} bound approval={decision['display_id']}",
    )
    return updated


def execute_bound(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    suggestion_id: UUID,
    body: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    """Call the existing mocked execute path. Never live Execute. Never clear children."""
    require_oi_enabled()
    set_tenant_guc(connection, tenant_id)
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    if payload.get("execute_automatically") is True:
        raise _gate("execute_automatically is never authorization", "execute_automatically_denied")
    suggestion = get_suggestion(connection, tenant_id, suggestion_id)
    if suggestion is None:
        raise _gate("suggestion was not found", "not_found")
    if not suggestion["executable"]:
        code = (
            "auto_remediation_forbidden"
            if suggestion.get("auto_remediation") == "NO"
            else "confidence_too_low"
        )
        _record_attempt(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            suggestion_id=suggestion_id,
            kind="BLOCKED",
            outcome="denied",
            error_code=code,
        )
        raise _gate("high confidence is not authorization", code)
    if suggestion.get("approval_id") in (None, ""):
        _record_attempt(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            suggestion_id=suggestion_id,
            kind="BLOCKED",
            outcome="denied",
            error_code="approval_missing",
        )
        _audit(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            action="intelligence.remediation.execute_blocked",
            suggestion_id=suggestion_id,
            summary=f"{suggestion['display_id']} approval absent",
        )
        raise _gate("execution authorization was not found", "approval_missing")
    if suggestion["status"] in {"SUCCESS", "VERIFYING", "EXECUTING"} and suggestion.get(
        "execution_id"
    ):
        _record_attempt(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            suggestion_id=suggestion_id,
            kind="DUPLICATE",
            outcome="replay",
            execution_id=UUID(str(suggestion["execution_id"])),
            error_code="duplicate_execution",
        )
        raise _gate("duplicate execution request", "duplicate_execution")
    if int(suggestion["attempt_count"]) >= int(suggestion["max_attempts"]):
        _record_attempt(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            suggestion_id=suggestion_id,
            kind="BLOCKED",
            outcome="denied",
            error_code="retry_cap",
        )
        raise _gate("retry cap reached", "retry_cap")
    if idempotency_key:
        prior = find_idempotency(connection, tenant_id, idempotency_key)
        if prior is not None:
            _record_attempt(
                connection,
                tenant_id=tenant_id,
                actor=actor,
                suggestion_id=suggestion_id,
                kind="DUPLICATE",
                outcome="replay",
                execution_id=UUID(str(prior["id"])),
                error_code="duplicate_execution",
            )
            raise _gate("duplicate execution request", "duplicate_execution")
    target_id = str(payload.get("target_id") or suggestion.get("target_id") or "")
    if not target_id:
        raise _gate("target_id is required", "target_not_allowed")
    allowed = lab_targets()
    if target_id not in allowed:
        _record_attempt(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            suggestion_id=suggestion_id,
            kind="BLOCKED",
            outcome="denied",
            error_code="target_not_allowed",
            detail={"target_id": target_id},
        )
        raise _gate("target is not a predefined lab fixture", "target_not_allowed")
    parameters = payload.get("parameters") if isinstance(payload.get("parameters"), dict) else {}
    parameter_digest = str(
        payload.get("parameter_digest") or suggestion.get("parameter_digest") or ""
    )
    _update_suggestion(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        suggestion_id=suggestion_id,
        fields={"status": "EXECUTING", "attempt_count": int(suggestion["attempt_count"]) + 1},
    )
    try:
        execution = create_execution(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            body={
                "approval_id": suggestion["approval_id"],
                "target_id": target_id,
                "environment": LAB_ENVIRONMENT,
                "parameter_digest": parameter_digest,
                "parameters": parameters,
                "capability": payload.get("capability") or "collect_diagnostics",
            },
            idempotency_key=idempotency_key,
            correlation_id=correlation_id,
        )
    except (
        ApprovalMissingError,
        ApprovalExpiredError,
        ApprovalInvalidatedError,
        ParameterMismatchError,
        TargetMismatchError,
        TargetNotAllowedError,
        ExecuteAutomaticallyError,
        GateError,
    ) as exc:
        code = getattr(exc, "code", "gates_incomplete")
        status = "EXPIRED" if code == "approval_expired" else "FAILED"
        _update_suggestion(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            suggestion_id=suggestion_id,
            fields={"status": status, "last_error_code": code},
        )
        _record_attempt(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            suggestion_id=suggestion_id,
            kind="BLOCKED",
            outcome="denied",
            error_code=code,
        )
        _audit(
            connection,
            tenant_id=tenant_id,
            actor=actor,
            action="intelligence.remediation.execute_blocked",
            suggestion_id=suggestion_id,
            summary=f"{suggestion['display_id']} blocked code={code}",
        )
        raise _translate_gate(exc) from exc
    next_status = "VERIFYING" if execution["state"] == "completed" else "FAILED"
    updated = _update_suggestion(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        suggestion_id=suggestion_id,
        fields={
            "status": next_status,
            "execution_id": execution["id"],
            "last_error_code": execution.get("error_code"),
            "evidence": {"execution": execution, "child_events_uncleared": True},
        },
    )
    _record_attempt(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        suggestion_id=suggestion_id,
        kind="EXECUTE",
        outcome=execution["state"],
        execution_id=UUID(str(execution["id"])),
        error_code=execution.get("error_code"),
    )
    _audit(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action="intelligence.remediation.executed",
        suggestion_id=suggestion_id,
        summary=f"{suggestion['display_id']} mocked {execution['state']}",
    )
    never_clear_related_events(connection)
    return updated


def verify_bound(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor: str,
    suggestion_id: UUID,
    body: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    correlation_id: UUID | None = None,
) -> dict[str, Any]:
    """Independent verification. Successful mocked exit is not recovery."""
    set_tenant_guc(connection, tenant_id)
    payload = dict(body or {})
    payload.pop("tenant_id", None)
    suggestion = get_suggestion(connection, tenant_id, suggestion_id)
    if suggestion is None:
        raise _gate("suggestion was not found", "not_found")
    if suggestion.get("execution_id") in (None, ""):
        raise _gate("execution is not ready for independent validation", "not_ready")
    if suggestion["status"] not in {"VERIFYING", "FAILED"}:
        raise _gate("suggestion is not ready for independent validation", "not_ready")
    request_rollback = payload.get("request_rollback") is True
    validation = create_validation(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        execution_id=UUID(str(suggestion["execution_id"])),
        body={"request_rollback": request_rollback},
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
    )
    recovered = bool(validation.get("recovered"))
    rollback_attempted = bool(validation.get("rollback_attempted"))
    if recovered:
        status = "SUCCESS"
        error_code = None
    elif rollback_attempted:
        status = "ROLLED_BACK"
        error_code = "verification_failed"
    else:
        status = "FAILED"
        error_code = "verification_failed"
    evidence = dict(suggestion.get("evidence") or {})
    evidence["validation"] = validation
    evidence["child_events_uncleared"] = True
    updated = _update_suggestion(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        suggestion_id=suggestion_id,
        fields={
            "status": status,
            "validation_id": validation["id"],
            "last_error_code": error_code,
            "evidence": evidence,
        },
    )
    _record_attempt(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        suggestion_id=suggestion_id,
        kind="ROLLBACK" if request_rollback else "VERIFY",
        outcome=status,
        execution_id=UUID(str(suggestion["execution_id"])),
        validation_id=UUID(str(validation["id"])),
        error_code=error_code,
        detail={"recovered": recovered, "rollback_attempted": rollback_attempted},
    )
    action = (
        "intelligence.remediation.rollback_recorded"
        if request_rollback
        else (
            "intelligence.remediation.verified"
            if recovered
            else "intelligence.remediation.verification_failed"
        )
    )
    _audit(
        connection,
        tenant_id=tenant_id,
        actor=actor,
        action=action,
        suggestion_id=suggestion_id,
        summary=(
            f"{suggestion['display_id']} recovered={recovered} "
            f"rollback_attempted={rollback_attempted}"
        ),
    )
    never_clear_related_events(connection)
    return updated


def remediations_for_event(
    connection: Connection, tenant_id: UUID, event_id: UUID
) -> dict[str, Any]:
    items = list_suggestions_for_event(connection, tenant_id, event_id)
    return {
        "items": items,
        "mocked": True,
        "live_execute": False,
        "child_events_uncleared": True,
        "auto_remediation_is_metadata": True,
    }


# Kept for tests and callers: this module never writes events.normalized.status.
def never_clear_related_events(_connection: Connection, *_args: Any, **_kwargs: Any) -> None:
    return None
