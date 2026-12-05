"""Synthetic events on the Tenant Alpha device estate.

Each platform has a causal chain from a virtual machine to a service or
container symptom. Resource identity is the configuration item external
id, so root cause and impact use the existing CMDB relationships.
Source is synthetic_lab. Not a live collector. IBM i is not included.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import TENANT_ALPHA_ID

TECH_LABELS = {
    "linux_virtual_machine": "Linux virtual machine",
    "linux_container": "Linux container",
    "windows_virtual_machine": "Windows virtual machine",
    "windows_container": "Windows container",
    "aws_virtual_machine": "AWS virtual machine",
    "aws_container": "AWS container",
    "azure_virtual_machine": "Azure virtual machine",
    "azure_container": "Azure container",
    "database": "Database",
    "network": "Network",
    "application_service": "Application service",
}


@dataclass(frozen=True)
class EstateSignal:
    key: str
    summary: str
    identity: str
    ci_class: str
    platform: str
    chain: str
    severity: str
    minutes_ago: int
    error_code: str
    metric_name: str
    metric_value: float


@dataclass(frozen=True)
class SignalEdge:
    source: str
    target: str
    rel_type: str


def _signal(
    key: str,
    summary: str,
    identity: str,
    ci_class: str,
    platform: str,
    chain: str,
    severity: str,
    minutes_ago: int,
    error_code: str,
    metric_name: str,
    metric_value: float,
) -> EstateSignal:
    return EstateSignal(
        key=key,
        summary=summary,
        identity=identity,
        ci_class=ci_class,
        platform=platform,
        chain=chain,
        severity=severity,
        minutes_ago=minutes_ago,
        error_code=error_code,
        metric_name=metric_name,
        metric_value=metric_value,
    )


ESTATE_SIGNALS: tuple[EstateSignal, ...] = (
    _signal(
        "est-lnx-db",
        "alpha-lnx-db-01 disk await 240ms",
        "lab:linux:vm:alpha-lnx-db-01",
        "linux_virtual_machine",
        "linux",
        "linux",
        "critical",
        40,
        "EIO",
        "disk_await_ms",
        240,
    ),
    _signal(
        "est-pg",
        "alpha-pg-checkout too many connections",
        "lab:database:alpha-pg-checkout",
        "database",
        "linux",
        "linux",
        "major",
        32,
        "53300",
        "connections",
        180,
    ),
    _signal(
        "est-lnx-api",
        "checkout-api upstream timeout",
        "lab:linux:container:checkout-api",
        "linux_container",
        "linux",
        "linux",
        "major",
        24,
        "504",
        "upstream_timeout_ms",
        8000,
    ),
    _signal(
        "est-lnx-web",
        "checkout-web HTTP 502 from the API",
        "lab:linux:container:checkout-web",
        "linux_container",
        "linux",
        "linux",
        "major",
        18,
        "502",
        "http_5xx",
        40,
    ),
    _signal(
        "est-lnx-worker",
        "checkout-worker queue lag",
        "lab:linux:container:checkout-worker",
        "linux_container",
        "linux",
        "linux",
        "warning",
        16,
        "QUEUE_LAG",
        "lag_seconds",
        90,
    ),
    _signal(
        "est-lnx-app01",
        "alpha-lnx-app-01 run queue saturated",
        "lab:linux:vm:alpha-lnx-app-01",
        "linux_virtual_machine",
        "linux",
        "linux",
        "major",
        14,
        "LOAD",
        "load_avg",
        18,
    ),
    _signal(
        "est-app",
        "Checkout application error rate",
        "lab:service:checkout-app",
        "application_service",
        "linux",
        "linux",
        "major",
        10,
        "HTTP_5XX",
        "error_rate",
        12.4,
    ),
    _signal(
        "est-net",
        "lab-phx-app packet loss",
        "lab:network:lab-phx-app",
        "network",
        "lab",
        "linux",
        "warning",
        45,
        "PACKET_LOSS",
        "loss_pct",
        8,
    ),
    _signal(
        "est-win-ad",
        "alpha-win-ad-01 Netlogon 5722",
        "lab:windows:vm:alpha-win-ad-01",
        "windows_virtual_machine",
        "windows",
        "windows",
        "critical",
        38,
        "5722",
        "failed_logons",
        60,
    ),
    _signal(
        "est-win-iis",
        "alpha-win-iis-01 application pool recycle 5005",
        "lab:windows:vm:alpha-win-iis-01",
        "windows_virtual_machine",
        "windows",
        "windows",
        "warning",
        28,
        "5005",
        "app_pool_recycles",
        6,
    ),
    _signal(
        "est-win-bill",
        "billing-api authentication failures",
        "lab:windows:container:billing-api",
        "windows_container",
        "windows",
        "windows",
        "major",
        22,
        "0x80090322",
        "auth_failures",
        40,
    ),
    _signal(
        "est-win-report",
        "report-worker authentication failures",
        "lab:windows:container:report-worker",
        "windows_container",
        "windows",
        "windows",
        "warning",
        20,
        "0x80090322",
        "auth_failures",
        12,
    ),
    _signal(
        "est-dir",
        "Lab directory bind timeouts",
        "lab:service:directory",
        "application_service",
        "windows",
        "windows",
        "major",
        12,
        "LDAP_TIMEOUT",
        "bind_failures",
        25,
    ),
    _signal(
        "est-aws-ec2",
        "alpha-ec2-checkout-a instance status check failed",
        "lab:aws:vm:alpha-ec2-checkout-a",
        "aws_virtual_machine",
        "aws",
        "aws",
        "critical",
        36,
        "INSTANCE_STATUS",
        "status_check_failed",
        1,
    ),
    _signal(
        "est-aws-ecs",
        "checkout-ecs-api task stopped",
        "lab:aws:container:checkout-ecs-api",
        "aws_container",
        "aws",
        "aws",
        "major",
        26,
        "TASK_STOPPED",
        "exit_code",
        137,
    ),
    _signal(
        "est-aws-eks",
        "checkout-eks-web target 5xx",
        "lab:aws:container:checkout-eks-web",
        "aws_container",
        "aws",
        "aws",
        "warning",
        22,
        "ELB_5XX",
        "http_5xx",
        15,
    ),
    _signal(
        "est-store",
        "Cloud storefront HTTP 502 from ECS",
        "lab:service:storefront",
        "application_service",
        "aws",
        "aws",
        "major",
        8,
        "HTTP_502",
        "error_rate",
        9.1,
    ),
    _signal(
        "est-az-vm",
        "alpha-azvm-app-01 CPU saturation",
        "lab:azure:vm:alpha-azvm-app-01",
        "azure_virtual_machine",
        "azure",
        "azure-aks",
        "critical",
        34,
        "CPU_SATURATION",
        "cpu_pct",
        98,
    ),
    _signal(
        "est-az-aks",
        "checkout-aks-api OOMKilled",
        "lab:azure:container:checkout-aks-api",
        "azure_container",
        "azure",
        "azure-aks",
        "major",
        24,
        "OOMKILLED",
        "restart_count",
        7,
    ),
    _signal(
        "est-az-vm2",
        "alpha-azvm-app-02 memory pressure",
        "lab:azure:vm:alpha-azvm-app-02",
        "azure_virtual_machine",
        "azure",
        "azure-aci",
        "major",
        33,
        "MEMORY_PRESSURE",
        "memory_pct",
        96,
    ),
    _signal(
        "est-az-aci",
        "checkout-aci-worker restart loop",
        "lab:azure:container:checkout-aci-worker",
        "azure_container",
        "azure",
        "azure-aci",
        "warning",
        21,
        "CONTAINER_RESTART",
        "restart_count",
        4,
    ),
)

SIGNAL_EDGES: tuple[SignalEdge, ...] = (
    SignalEdge("est-lnx-db", "est-pg", "CAUSES"),
    SignalEdge("est-lnx-db", "est-pg", "PRECEDES"),
    SignalEdge("est-pg", "est-lnx-api", "CAUSES"),
    SignalEdge("est-lnx-api", "est-lnx-web", "CAUSES"),
    SignalEdge("est-lnx-api", "est-lnx-worker", "CAUSES"),
    SignalEdge("est-lnx-api", "est-lnx-app01", "CAUSES"),
    SignalEdge("est-lnx-web", "est-app", "CAUSES"),
    SignalEdge("est-lnx-db", "est-app", "CAUSES"),
    SignalEdge("est-lnx-db", "est-app", "PRECEDES"),
    SignalEdge("est-net", "est-app", "POTENTIALLY_CAUSES"),
    SignalEdge("est-net", "est-app", "PRECEDES"),
    SignalEdge("est-win-ad", "est-win-iis", "CAUSES"),
    SignalEdge("est-win-ad", "est-win-bill", "CAUSES"),
    SignalEdge("est-win-bill", "est-win-report", "CAUSES"),
    SignalEdge("est-win-bill", "est-dir", "CAUSES"),
    SignalEdge("est-win-ad", "est-dir", "CAUSES"),
    SignalEdge("est-win-ad", "est-dir", "PRECEDES"),
    SignalEdge("est-aws-ec2", "est-aws-ecs", "CAUSES"),
    SignalEdge("est-aws-ecs", "est-aws-eks", "CAUSES"),
    SignalEdge("est-aws-ecs", "est-store", "CAUSES"),
    SignalEdge("est-aws-ec2", "est-store", "CAUSES"),
    SignalEdge("est-aws-ec2", "est-store", "PRECEDES"),
    SignalEdge("est-az-vm", "est-az-aks", "CAUSES"),
    SignalEdge("est-az-vm", "est-az-aks", "PRECEDES"),
    SignalEdge("est-az-vm2", "est-az-aci", "CAUSES"),
    SignalEdge("est-az-vm2", "est-az-aci", "PRECEDES"),
)

# Symptom event key -> configuration item external id of the leading root.
RCA_ROOTS = {
    "est-app": "lab:linux:vm:alpha-lnx-db-01",
    "est-dir": "lab:windows:vm:alpha-win-ad-01",
    "est-store": "lab:aws:vm:alpha-ec2-checkout-a",
    "est-az-aks": "lab:azure:vm:alpha-azvm-app-01",
    "est-az-aci": "lab:azure:vm:alpha-azvm-app-02",
}

IMPACT_KEYS = ("est-lnx-db", "est-win-ad", "est-aws-ec2", "est-az-vm", "est-az-vm2")


def causal_cycle() -> list[str]:
    """Return one CAUSES cycle if the catalog has one."""
    outgoing: dict[str, list[str]] = {}
    for edge in SIGNAL_EDGES:
        if edge.rel_type != "CAUSES":
            continue
        outgoing.setdefault(edge.source, []).append(edge.target)
    visiting: set[str] = set()
    visited: set[str] = set()

    def walk(node: str, path: list[str]) -> list[str]:
        if node in visiting:
            return [*path, node]
        if node in visited:
            return []
        visiting.add(node)
        for nxt in outgoing.get(node, []):
            found = walk(nxt, [*path, node])
            if found:
                return found
        visiting.remove(node)
        visited.add(node)
        return []

    for start in outgoing:
        found = walk(start, [])
        if found:
            return found
    return []


def apply_estate_signals(connection: Connection) -> None:
    """Insert Tenant Alpha estate events, edges, CI links, RCA, and impact."""
    from itsm_api.modules.events.graph import (
        EDGE_TYPES,
        GraphValidationError,
        canonicalize_endpoints,
        create_relationship,
        find_live_edge,
    )
    from itsm_api.modules.events.links import upsert_record_link
    from itsm_api.modules.events.service import ingest_event
    from itsm_api.modules.intelligence.impact import assess_impact, latest_impact_for_event
    from itsm_api.modules.intelligence.rca import assess_root_cause, latest_rca_for_event
    from itsm_api.tenancy import set_tenant_guc

    set_tenant_guc(connection, TENANT_ALPHA_ID)
    actor = "platform.seed"
    now = datetime.now(UTC)
    created: dict[str, dict] = {}

    for signal in ESTATE_SIGNALS:
        body = {
            "source": "synthetic_lab",
            "external_id": signal.key,
            "event_class": "alert",
            "severity": signal.severity,
            "status": "open",
            "summary": signal.summary,
            "observed_at": (now - timedelta(minutes=signal.minutes_ago)).isoformat(),
            "resource": {"identity": signal.identity, "name": signal.summary},
            "labels": {
                "estate_chain": signal.chain,
                "platform": signal.platform,
                "technology": signal.ci_class,
                "technology_label": TECH_LABELS[signal.ci_class],
            },
            "metrics": {"name": signal.metric_name, "value": signal.metric_value},
            "extensions": {
                "error_code": signal.error_code,
                "platform": signal.platform,
                "ci_external_id": signal.identity,
            },
        }
        event, _inserted = ingest_event(
            connection,
            tenant_id=TENANT_ALPHA_ID,
            actor=actor,
            body=body,
            idempotency_key=f"seed-est-evt-{signal.key}",
        )
        created[signal.key] = event

    def _edge(source_key: str, target_key: str, relationship_type: str) -> None:
        spec = EDGE_TYPES[relationship_type]
        source_id, target_id = canonicalize_endpoints(
            UUID(created[source_key]["id"]),
            UUID(created[target_key]["id"]),
            spec,
        )
        if find_live_edge(connection, TENANT_ALPHA_ID, source_id, target_id, relationship_type):
            return
        try:
            create_relationship(
                connection,
                tenant_id=TENANT_ALPHA_ID,
                actor=actor,
                body={
                    "source_event_id": created[source_key]["id"],
                    "target_event_id": created[target_key]["id"],
                    "relationship_type": relationship_type,
                    "status": "ACTIVE",
                    "creation_method": "SEED",
                },
            )
        except GraphValidationError as exc:
            if getattr(exc, "code", "") == "duplicate_live_edge":
                return
            raise

    for edge in SIGNAL_EDGES:
        _edge(edge.source, edge.target, edge.rel_type)

    for signal in ESTATE_SIGNALS:
        row = connection.execute(
            text(
                """
                SELECT id FROM cmdb.items
                WHERE tenant_id = :tenant_id AND external_id = :external_id
                ORDER BY created_at ASC LIMIT 1
                """
            ),
            {"tenant_id": TENANT_ALPHA_ID, "external_id": signal.identity},
        ).fetchone()
        if row is None:
            continue
        upsert_record_link(
            connection,
            tenant_id=TENANT_ALPHA_ID,
            actor=actor,
            body={
                "event_id": created[signal.key]["id"],
                "related_type": "CI",
                "related_id": str(row.id),
                "relationship_type": "ASSOCIATED",
                "creation_method": "SEED",
            },
        )

    for focus_key in RCA_ROOTS:
        event_id = UUID(created[focus_key]["id"])
        if latest_rca_for_event(connection, TENANT_ALPHA_ID, event_id) is None:
            assess_root_cause(
                connection,
                tenant_id=TENANT_ALPHA_ID,
                event_id=event_id,
                actor=actor,
                creation_method="SEED",
            )
    for root_key in IMPACT_KEYS:
        event_id = UUID(created[root_key]["id"])
        if latest_impact_for_event(connection, TENANT_ALPHA_ID, event_id) is None:
            assess_impact(
                connection,
                tenant_id=TENANT_ALPHA_ID,
                event_id=event_id,
                actor=actor,
                creation_method="SEED",
            )
