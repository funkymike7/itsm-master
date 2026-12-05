"""Lab job handlers. Agents never publish, execute, or call a live LLM."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.modules.intelligence.common import IntelligenceValidationError
from itsm_api.modules.intelligence.proposals import create_proposal
from itsm_api.modules.intelligence.replay import run_replay
from itsm_api.modules.intelligence.sources import refresh_all_sources
from itsm_api.modules.intelligence.types import JOB_TYPES


def _ids(schedule: dict[str, Any], run: dict[str, Any]) -> tuple[UUID, UUID]:
    return UUID(str(schedule["id"])), UUID(str(run["id"]))


def job_vendor_documentation(
    connection: Connection, schedule: dict[str, Any], run: dict[str, Any]
) -> dict[str, Any]:
    tenant_id = UUID(str(schedule["tenant_id"]))
    schedule_id, run_id = _ids(schedule, run)
    return refresh_all_sources(
        connection,
        tenant_id=tenant_id,
        actor="agent:vendor_documentation",
        schedule_id=schedule_id,
        run_id=run_id,
    )


def job_unknown_event_analysis(
    connection: Connection, schedule: dict[str, Any], run: dict[str, Any]
) -> dict[str, Any]:
    tenant_id = UUID(str(schedule["tenant_id"]))
    schedule_id, run_id = _ids(schedule, run)
    count = connection.execute(
        text(
            """
            SELECT count(*) FROM intelligence.assessments
            WHERE tenant_id = :tenant_id AND decision IN ('UNKNOWN', 'AMBIGUOUS')
            """
        ),
        {"tenant_id": tenant_id},
    ).scalar_one()
    proposal = None
    if int(count or 0) > 0:
        proposal = create_proposal(
            connection,
            tenant_id=tenant_id,
            actor="agent:unknown_event_analysis",
            body={
                "schedule_id": schedule_id,
                "run_id": run_id,
                "target_kind": "unknown_cluster",
                "proposed_revision": {
                    "unknown_count": int(count),
                    "priority": {
                        "frequency": 30,
                        "service_impact": 25,
                        "severity": 20,
                        "environment_breadth": 10,
                        "recurrence": 10,
                        "staleness": 5,
                    },
                },
                "provenance": {"method": "unknown_event_analysis", "unverified": True},
                "status": "IN_REVIEW",
            },
        )
    proposal_id = None if proposal is None else proposal["id"]
    return {"unknown_count": int(count or 0), "proposal_id": proposal_id}


def job_definition_expansion_calibration(
    connection: Connection, schedule: dict[str, Any], run: dict[str, Any]
) -> dict[str, Any]:
    tenant_id = UUID(str(schedule["tenant_id"]))
    schedule_id, run_id = _ids(schedule, run)
    replay = run_replay(
        connection,
        tenant_id=tenant_id,
        actor="agent:definition_expansion_calibration",
        schedule_id=schedule_id,
        run_id=run_id,
    )
    return {
        "replay_id": replay.get("id"),
        "production_weights_changed": False,
        "mode": "SHADOW",
    }


def job_noop(
    connection: Connection, schedule: dict[str, Any], run: dict[str, Any]
) -> dict[str, Any]:
    return {"job_type": schedule["job_type"], "skipped": True, "reason": "lab stub"}


HANDLERS = {
    "vendor_documentation": job_vendor_documentation,
    "unknown_event_analysis": job_unknown_event_analysis,
    "definition_expansion_calibration": job_definition_expansion_calibration,
}


def handler_for(job_type: str):
    if job_type not in JOB_TYPES:
        raise IntelligenceValidationError("unknown job_type", code="invalid_job_type")
    return HANDLERS.get(job_type, job_noop)
