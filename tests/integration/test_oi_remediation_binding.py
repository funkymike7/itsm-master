"""Bind AUTO_REMEDIATION to mocked execute. No live Execute. No live LLM."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import psycopg
import pytest
from sqlalchemy import create_engine, text
from tests.conftest import sqlalchemy_to_psycopg

from itsm_api.errors import load_openapi
from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.modules.approval.service import create_decision
from itsm_api.modules.approval.types import canonical_parameter_digest
from itsm_api.modules.automation.service import create_package
from itsm_api.modules.automation.types import r0_lab_body
from itsm_api.modules.events.graph import create_relationship
from itsm_api.modules.events.service import get_event, ingest_event
from itsm_api.modules.execution.runner import reset_lab_fixtures, set_fixture_status
from itsm_api.modules.intelligence.common import IntelligenceValidationError
from itsm_api.modules.intelligence.identify import identify_event
from itsm_api.modules.intelligence.remediation import (
    bind_approval,
    evaluate_event,
    execute_bound,
    get_suggestion,
    verify_bound,
)
from itsm_api.tenancy import set_tenant_guc, set_tenant_guc_psycopg

pytestmark = pytest.mark.integration

AUTHOR = "lab-alpha-agent"
REVIEWER = "lab-alpha-admin"
EXECUTOR = "lab-alpha-executor"
R0_TARGET = "ci-lab-workload"
R1_TARGET = "ci-lab-workload-r1"


def _engine():
    return create_engine(os.environ["DATABASE_URL"])


def _ingest(conn, body: dict) -> dict:
    created, inserted = ingest_event(
        conn,
        tenant_id=TENANT_ALPHA_ID,
        actor=AUTHOR,
        body=body,
        idempotency_key=f"idem-{uuid4().hex}",
    )
    assert inserted is True
    return created


def _pg_event(conn) -> dict:
    return _ingest(
        conn,
        {
            "source": "synthetic_lab",
            "external_id": f"pg-{uuid4().hex[:12]}",
            "event_class": "alert",
            "severity": "MAJOR",
            "short_description": "PostgreSQL connection exhaustion",
            "original_message": "FATAL: too many connections for role",
            "error_code": "53300",
            "error_namespace": "SQLSTATE",
            "platform": "PostgreSQL",
        },
    )


def _candidate(conn, *, max_attempts: int = 3) -> dict:
    created = _pg_event(conn)
    identified = identify_event(
        conn,
        tenant_id=TENANT_ALPHA_ID,
        event_id=UUID(created["id"]),
        actor=AUTHOR,
    )
    assert identified["decision"] == "IDENTIFIED"
    assert identified["auto_remediation"] == "REVIEW"
    suggestion = evaluate_event(
        conn,
        tenant_id=TENANT_ALPHA_ID,
        actor=AUTHOR,
        event_id=UUID(created["id"]),
        max_attempts=max_attempts,
    )
    assert suggestion["high_confidence"] is True
    assert suggestion["executable"] is True
    assert suggestion["status"] == "CANDIDATE"
    return suggestion


def _package(conn) -> dict:
    suffix = uuid4().hex[:8]
    body = r0_lab_body(documentation=f"OI-007 lab package {suffix} is mocked only.\n")
    body["package_key"] = f"lab.linux.oi007-{suffix}"
    return create_package(
        conn,
        tenant_id=TENANT_ALPHA_ID,
        actor=AUTHOR,
        body=body,
        idempotency_key=f"pkg-{suffix}",
        correlation_id=None,
    )


def _authorize(conn, *, target_id: str = R0_TARGET, digest: str | None = None) -> dict:
    package = _package(conn)
    parameter_digest = digest or canonical_parameter_digest({})
    return create_decision(
        conn,
        tenant_id=TENANT_ALPHA_ID,
        actor=REVIEWER,
        body={
            "action": "authorize_execution",
            "package_id": package["id"],
            "artifact_sha256": package["digest_sha256"],
            "parameter_digest": parameter_digest,
            "target_id": target_id,
            "environment": "lab",
            "policy_version": 1,
            "expires_at": (datetime.now(UTC) + timedelta(hours=2)).isoformat(),
        },
        idempotency_key=f"apr-{uuid4().hex}",
        correlation_id=None,
    )


def test_high_confidence_without_approval_cannot_execute(migrated_database: None) -> None:
    engine = _engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        suggestion = _candidate(conn)
        with pytest.raises(IntelligenceValidationError) as exc:
            execute_bound(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor=EXECUTOR,
                suggestion_id=UUID(str(suggestion["id"])),
            )
        assert exc.value.code == "approval_missing"
        still = get_suggestion(conn, TENANT_ALPHA_ID, UUID(str(suggestion["id"])))
        assert still is not None
        assert still["execution_id"] is None
        assert still["status"] == "CANDIDATE"


def test_no_flag_never_executes(migrated_database: None) -> None:
    engine = _engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        created = _ingest(
            conn,
            {
                "source": "synthetic_lab",
                "external_id": f"ora-{uuid4().hex[:12]}",
                "event_class": "alert",
                "severity": "warning",
                "short_description": "Oracle unique constraint violated",
                "original_message": "ORA-00001 unique constraint violated",
                "error_code": "ORA-00001",
                "platform": "Oracle Database",
            },
        )
        identified = identify_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=UUID(created["id"]),
            actor=AUTHOR,
        )
        suggestion = evaluate_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=AUTHOR,
            event_id=UUID(created["id"]),
        )
        if identified.get("auto_remediation") == "NO":
            assert suggestion["executable"] is False
            assert suggestion["status"] == "NOT_EVALUATED"
            with pytest.raises(IntelligenceValidationError) as exc:
                execute_bound(
                    conn,
                    tenant_id=TENANT_ALPHA_ID,
                    actor=EXECUTOR,
                    suggestion_id=UUID(str(suggestion["id"])),
                )
            assert exc.value.code == "auto_remediation_forbidden"


def test_expired_or_changed_parameters_block_execute(migrated_database: None) -> None:
    engine = _engine()
    digest = canonical_parameter_digest({})
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        suggestion = _candidate(conn)
        decision = _authorize(conn, digest=digest)
        bind_approval(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=REVIEWER,
            suggestion_id=UUID(str(suggestion["id"])),
            body={
                "approval_id": decision["id"],
                "target_id": R0_TARGET,
                "parameter_digest": digest,
            },
        )
        with pytest.raises(IntelligenceValidationError) as changed:
            execute_bound(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor=EXECUTOR,
                suggestion_id=UUID(str(suggestion["id"])),
                body={"parameter_digest": "a" * 64, "target_id": R0_TARGET},
            )
        assert changed.value.code == "parameter_digest_mismatch"

    migrator = os.environ["DATABASE_MIGRATOR_URL"]
    with psycopg.connect(sqlalchemy_to_psycopg(migrator)) as raw:
        raw.execute(
            "UPDATE approval.decisions SET expires_at = now() - interval '2 minutes' WHERE id = %s",
            [decision["id"]],
        )
        raw.commit()

    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        rebound = _candidate(conn)
        expired = _authorize(conn, digest=digest)
        bind_approval(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=REVIEWER,
            suggestion_id=UUID(str(rebound["id"])),
            body={
                "approval_id": expired["id"],
                "target_id": R0_TARGET,
                "parameter_digest": digest,
            },
        )
    with psycopg.connect(sqlalchemy_to_psycopg(migrator)) as raw:
        raw.execute(
            "UPDATE approval.decisions SET expires_at = now() - interval '2 minutes' WHERE id = %s",
            [expired["id"]],
        )
        raw.commit()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        with pytest.raises(IntelligenceValidationError) as exc:
            execute_bound(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor=EXECUTOR,
                suggestion_id=UUID(str(rebound["id"])),
                body={"parameter_digest": digest, "target_id": R0_TARGET},
            )
        assert exc.value.code == "approval_expired"
        after = get_suggestion(conn, TENANT_ALPHA_ID, UUID(str(rebound["id"])))
        assert after is not None
        assert after["status"] == "EXPIRED"


def test_unauthorized_target_is_denied(migrated_database: None) -> None:
    engine = _engine()
    digest = canonical_parameter_digest({})
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        suggestion = _candidate(conn)
        decision = _authorize(conn, digest=digest)
        with pytest.raises(IntelligenceValidationError) as unbound:
            bind_approval(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor=REVIEWER,
                suggestion_id=UUID(str(suggestion["id"])),
                body={
                    "approval_id": decision["id"],
                    "target_id": "prod-db-01",
                    "parameter_digest": digest,
                },
            )
        assert unbound.value.code == "target_not_allowed"
        bound = bind_approval(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=REVIEWER,
            suggestion_id=UUID(str(suggestion["id"])),
            body={
                "approval_id": decision["id"],
                "target_id": R0_TARGET,
                "parameter_digest": digest,
            },
        )
        assert bound["status"] == "APPROVED"
        with pytest.raises(IntelligenceValidationError) as r1:
            execute_bound(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor=EXECUTOR,
                suggestion_id=UUID(str(suggestion["id"])),
                body={"target_id": R1_TARGET, "parameter_digest": digest},
            )
        assert r1.value.code in {"target_not_allowed", "target_mismatch"}


def test_duplicate_execute_and_verification_failure_and_retry_cap(
    migrated_database: None,
) -> None:
    reset_lab_fixtures()
    engine = _engine()
    digest = canonical_parameter_digest({})
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        suggestion = _candidate(conn, max_attempts=1)
        decision = _authorize(conn, digest=digest)
        bind_approval(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=REVIEWER,
            suggestion_id=UUID(str(suggestion["id"])),
            body={
                "approval_id": decision["id"],
                "target_id": R0_TARGET,
                "parameter_digest": digest,
            },
        )
        first = execute_bound(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=EXECUTOR,
            suggestion_id=UUID(str(suggestion["id"])),
            body={"target_id": R0_TARGET, "parameter_digest": digest},
        )
        assert first["status"] == "VERIFYING"
        assert first["execution_id"] is not None
        with pytest.raises(IntelligenceValidationError) as dup:
            execute_bound(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor=EXECUTOR,
                suggestion_id=UUID(str(suggestion["id"])),
                body={"target_id": R0_TARGET, "parameter_digest": digest},
            )
        assert dup.value.code == "duplicate_execution"
        set_fixture_status(TENANT_ALPHA_ID, R0_TARGET, "degraded")
        failed = verify_bound(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=REVIEWER,
            suggestion_id=UUID(str(suggestion["id"])),
            body={"request_rollback": True},
        )
        assert failed["status"] == "FAILED"
        assert failed["last_error_code"] == "verification_failed"
        audit = conn.execute(
            text(
                """
                SELECT action FROM audit.events
                WHERE tenant_id = :tenant_id
                  AND resource_id = :id
                  AND action = 'intelligence.remediation.rollback_recorded'
                """
            ),
            {"tenant_id": TENANT_ALPHA_ID, "id": str(suggestion["id"])},
        ).fetchone()
        assert audit is not None
        with pytest.raises(IntelligenceValidationError) as cap:
            execute_bound(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor=EXECUTOR,
                suggestion_id=UUID(str(suggestion["id"])),
                body={"target_id": R0_TARGET, "parameter_digest": digest},
            )
        assert cap.value.code == "retry_cap"


def test_parent_recovery_and_successful_mock_do_not_clear_child(
    migrated_database: None,
) -> None:
    reset_lab_fixtures()
    engine = _engine()
    digest = canonical_parameter_digest({})
    suffix = uuid4().hex[:8]
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        parent_body = {
            "source": "synthetic_lab",
            "external_id": f"p-{suffix}",
            "event_class": "alert",
            "severity": "MAJOR",
            "short_description": "PostgreSQL connection exhaustion",
            "original_message": "FATAL: too many connections for role",
            "error_code": "53300",
            "error_namespace": "SQLSTATE",
            "platform": "PostgreSQL",
            "status": "open",
        }
        child_body = {
            "source": "synthetic_lab",
            "external_id": f"c-{suffix}",
            "event_class": "alert",
            "severity": "warning",
            "short_description": "child query latency",
            "status": "open",
        }
        parent = _ingest(conn, parent_body)
        child = _ingest(conn, child_body)
        create_relationship(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=AUTHOR,
            body={
                "source_event_id": parent["id"],
                "target_event_id": child["id"],
                "relationship_type": "CAUSES",
                "status": "ACTIVE",
            },
        )
        identify_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=UUID(parent["id"]),
            actor=AUTHOR,
        )
        suggestion = evaluate_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=AUTHOR,
            event_id=UUID(parent["id"]),
        )
        assert suggestion["executable"] is True
        decision = _authorize(conn, digest=digest)
        bind_approval(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=REVIEWER,
            suggestion_id=UUID(str(suggestion["id"])),
            body={
                "approval_id": decision["id"],
                "target_id": R0_TARGET,
                "parameter_digest": digest,
            },
        )
        executed = execute_bound(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=EXECUTOR,
            suggestion_id=UUID(str(suggestion["id"])),
            body={"target_id": R0_TARGET, "parameter_digest": digest},
        )
        assert executed["status"] == "VERIFYING"
        verified = verify_bound(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=REVIEWER,
            suggestion_id=UUID(str(suggestion["id"])),
        )
        assert verified["status"] == "SUCCESS"
        assert verified["child_events_uncleared"] is True
        cleared, inserted = ingest_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=AUTHOR,
            body={
                **parent_body,
                "status": "cleared",
                "observed_at": datetime.now(UTC).isoformat(),
            },
            idempotency_key=f"idem-{uuid4().hex}",
        )
        assert inserted is False
        assert cleared["status"] == "cleared"
        child_after = get_event(conn, TENANT_ALPHA_ID, UUID(child["id"]))
        assert child_after is not None
        assert child_after["status"] == "open"


def test_beta_cannot_read_alpha_suggestions(migrated_database: None) -> None:
    engine = _engine()
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        suggestion = _candidate(conn)
        suggestion_id = suggestion["id"]

    url = sqlalchemy_to_psycopg(os.environ["DATABASE_URL"])
    with psycopg.connect(url) as app_conn:
        set_tenant_guc_psycopg(app_conn, TENANT_BETA_ID)
        beta = app_conn.execute(
            "SELECT count(*) FROM intelligence.remediation_suggestions WHERE id = %s",
            [suggestion_id],
        ).fetchone()
        assert beta is not None and beta[0] == 0
        set_tenant_guc_psycopg(app_conn, TENANT_ALPHA_ID)
        alpha = app_conn.execute(
            "SELECT count(*) FROM intelligence.remediation_suggestions WHERE id = %s",
            [suggestion_id],
        ).fetchone()
        assert alpha is not None and alpha[0] == 1


def test_openapi_unchanged_and_no_remediation_contract_routes(
    migrated_database: None,
) -> None:
    spec = load_openapi()
    assert spec["info"]["version"] == "0.9.0-phase9"
    paths = spec.get("paths") or {}
    assert not any("/intelligence/remediations" in path for path in paths)
    assert not any("AUTO_REMEDIATION" in path for path in paths)
