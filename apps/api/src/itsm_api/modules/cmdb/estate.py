"""Synthetic Tenant Alpha lab estate. Not a live cloud inventory.

Linux, Windows, AWS, and Azure each have virtual machines and containers.
Relationships use the existing adjacency types. Tenant Alpha only.
IBM i is not included. Execute stays mocked.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import NAMESPACE_URL, UUID, uuid5

from itsm_api.modules.cmdb.types import HIERARCHICAL_TYPES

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

SLICE_WORKLOAD_KEY = "slice-workload"


@dataclass(frozen=True)
class EstateItem:
    key: str
    display_id: str
    name: str
    ci_class: str
    external_id: str
    owner: str
    version: str
    attributes: dict[str, str]


@dataclass(frozen=True)
class EstateRel:
    key: str
    display_id: str
    from_key: str
    to_key: str
    rel_type: str


def _item(
    key: str,
    display_id: str,
    name: str,
    ci_class: str,
    external_id: str,
    *,
    owner: str,
    version: str,
    platform: str,
    form: str,
    os_name: str = "",
    site: str = "lab-phx",
    role: str = "",
    image: str = "",
) -> EstateItem:
    attributes = {"platform": platform, "form": form, "site": site}
    if os_name:
        attributes["os"] = os_name
    if role:
        attributes["role"] = role
    if image:
        attributes["image"] = image
    return EstateItem(
        key=key,
        display_id=display_id,
        name=name,
        ci_class=ci_class,
        external_id=external_id,
        owner=owner,
        version=version,
        attributes=attributes,
    )


def _rel(key: str, from_key: str, to_key: str, rel_type: str) -> EstateRel:
    return EstateRel(
        key=key,
        display_id=f"REL-EST-{key.upper()}",
        from_key=from_key,
        to_key=to_key,
        rel_type=rel_type,
    )


def item_id(key: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"itsm:cmdb:estate:{key}:alpha")


def rel_id(key: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"itsm:cmdb:estate-rel:{key}:alpha")


ESTATE_ITEMS: tuple[EstateItem, ...] = (
    _item(
        "biz-checkout",
        "CI-EST-BIZ",
        "Alpha checkout",
        "business_service",
        "lab:service:checkout",
        owner="platform",
        version="lab",
        platform="lab",
        form="service",
        role="business",
    ),
    _item(
        "app-checkout",
        "CI-EST-APP",
        "Checkout application",
        "application_service",
        "lab:service:checkout-app",
        owner="platform",
        version="1.8.2",
        platform="lab",
        form="service",
        role="app",
    ),
    _item(
        "app-directory",
        "CI-EST-DIR",
        "Lab directory",
        "application_service",
        "lab:service:directory",
        owner="platform.windows",
        version="2022",
        platform="windows",
        form="service",
        role="directory",
    ),
    _item(
        "app-storefront",
        "CI-EST-CLD",
        "Cloud storefront",
        "application_service",
        "lab:service:storefront",
        owner="platform",
        version="1.8.2",
        platform="lab",
        form="service",
        role="edge",
    ),
    _item(
        "cluster-k8s",
        "CI-EST-K8S",
        "alpha-k8s",
        "cluster",
        "lab:cluster:alpha-k8s",
        owner="platform.linux",
        version="1.31.2",
        platform="linux",
        form="cluster",
        role="platform",
    ),
    _item(
        "ns-checkout",
        "CI-EST-NS",
        "checkout",
        "namespace",
        "lab:namespace:checkout",
        owner="platform.linux",
        version="1.8.2",
        platform="linux",
        form="namespace",
        role="app",
    ),
    _item(
        "cluster-ecs",
        "CI-EST-ECS",
        "alpha-ecs",
        "cluster",
        "lab:cluster:alpha-ecs",
        owner="platform.aws",
        version="1.4",
        platform="aws",
        form="cluster",
        site="us-west-2",
        role="platform",
    ),
    _item(
        "cluster-eks",
        "CI-EST-EKS",
        "alpha-eks",
        "cluster",
        "lab:cluster:alpha-eks",
        owner="platform.aws",
        version="1.31.2",
        platform="aws",
        form="cluster",
        site="us-west-2",
        role="platform",
    ),
    _item(
        "cluster-aks",
        "CI-EST-AKS",
        "alpha-aks",
        "cluster",
        "lab:cluster:alpha-aks",
        owner="platform.azure",
        version="1.31.2",
        platform="azure",
        form="cluster",
        site="westus2",
        role="platform",
    ),
    _item(
        "lnx-app-01",
        "CI-EST-LNX-VM-01",
        "alpha-lnx-app-01",
        "linux_virtual_machine",
        "lab:linux:vm:alpha-lnx-app-01",
        owner="platform.linux",
        version="9.4",
        platform="linux",
        form="virtual_machine",
        os_name="RHEL 9.4",
        role="app",
    ),
    _item(
        "lnx-app-02",
        "CI-EST-LNX-VM-02",
        "alpha-lnx-app-02",
        "linux_virtual_machine",
        "lab:linux:vm:alpha-lnx-app-02",
        owner="platform.linux",
        version="9.4",
        platform="linux",
        form="virtual_machine",
        os_name="RHEL 9.4",
        role="app",
    ),
    _item(
        "lnx-db-01",
        "CI-EST-LNX-VM-03",
        "alpha-lnx-db-01",
        "linux_virtual_machine",
        "lab:linux:vm:alpha-lnx-db-01",
        owner="platform.linux",
        version="9.4",
        platform="linux",
        form="virtual_machine",
        os_name="RHEL 9.4",
        role="database",
    ),
    _item(
        "lnx-api",
        "CI-EST-LNX-CT-01",
        "checkout-api",
        "linux_container",
        "lab:linux:container:checkout-api",
        owner="platform.linux",
        version="1.8.2",
        platform="linux",
        form="container",
        image="checkout-api:1.8.2",
        role="app",
    ),
    _item(
        "lnx-web",
        "CI-EST-LNX-CT-02",
        "checkout-web",
        "linux_container",
        "lab:linux:container:checkout-web",
        owner="platform.linux",
        version="1.8.2",
        platform="linux",
        form="container",
        image="checkout-web:1.8.2",
        role="web",
    ),
    _item(
        "lnx-worker",
        "CI-EST-LNX-CT-03",
        "checkout-worker",
        "linux_container",
        "lab:linux:container:checkout-worker",
        owner="platform.linux",
        version="1.8.2",
        platform="linux",
        form="container",
        image="checkout-worker:1.8.2",
        role="worker",
    ),
    _item(
        "win-ad-01",
        "CI-EST-WIN-VM-01",
        "alpha-win-ad-01",
        "windows_virtual_machine",
        "lab:windows:vm:alpha-win-ad-01",
        owner="platform.windows",
        version="2022",
        platform="windows",
        form="virtual_machine",
        os_name="Windows Server 2022",
        role="directory",
    ),
    _item(
        "win-iis-01",
        "CI-EST-WIN-VM-02",
        "alpha-win-iis-01",
        "windows_virtual_machine",
        "lab:windows:vm:alpha-win-iis-01",
        owner="platform.windows",
        version="2022",
        platform="windows",
        form="virtual_machine",
        os_name="Windows Server 2022",
        role="app",
    ),
    _item(
        "win-billing",
        "CI-EST-WIN-CT-01",
        "billing-api",
        "windows_container",
        "lab:windows:container:billing-api",
        owner="platform.windows",
        version="3.4.1",
        platform="windows",
        form="container",
        image="billing-api:3.4.1",
        role="app",
    ),
    _item(
        "win-report",
        "CI-EST-WIN-CT-02",
        "report-worker",
        "windows_container",
        "lab:windows:container:report-worker",
        owner="platform.windows",
        version="3.4.1",
        platform="windows",
        form="container",
        image="report-worker:3.4.1",
        role="worker",
    ),
    _item(
        "aws-ec2-a",
        "CI-EST-AWS-VM-01",
        "alpha-ec2-checkout-a",
        "aws_virtual_machine",
        "lab:aws:vm:alpha-ec2-checkout-a",
        owner="platform.aws",
        version="2023",
        platform="aws",
        form="virtual_machine",
        os_name="Amazon Linux 2023",
        site="us-west-2",
        role="app",
    ),
    _item(
        "aws-ec2-b",
        "CI-EST-AWS-VM-02",
        "alpha-ec2-checkout-b",
        "aws_virtual_machine",
        "lab:aws:vm:alpha-ec2-checkout-b",
        owner="platform.aws",
        version="2023",
        platform="aws",
        form="virtual_machine",
        os_name="Amazon Linux 2023",
        site="us-west-2",
        role="web",
    ),
    _item(
        "aws-ecs",
        "CI-EST-AWS-CT-01",
        "checkout-ecs-api",
        "aws_container",
        "lab:aws:container:checkout-ecs-api",
        owner="platform.aws",
        version="1.8.2",
        platform="aws",
        form="container",
        site="us-west-2",
        image="checkout-ecs-api:1.8.2",
        role="app",
    ),
    _item(
        "aws-eks",
        "CI-EST-AWS-CT-02",
        "checkout-eks-web",
        "aws_container",
        "lab:aws:container:checkout-eks-web",
        owner="platform.aws",
        version="1.8.2",
        platform="aws",
        form="container",
        site="us-west-2",
        image="checkout-eks-web:1.8.2",
        role="web",
    ),
    _item(
        "az-vm-01",
        "CI-EST-AZ-VM-01",
        "alpha-azvm-app-01",
        "azure_virtual_machine",
        "lab:azure:vm:alpha-azvm-app-01",
        owner="platform.azure",
        version="24.04",
        platform="azure",
        form="virtual_machine",
        os_name="Ubuntu 24.04",
        site="westus2",
        role="app",
    ),
    _item(
        "az-vm-02",
        "CI-EST-AZ-VM-02",
        "alpha-azvm-app-02",
        "azure_virtual_machine",
        "lab:azure:vm:alpha-azvm-app-02",
        owner="platform.azure",
        version="24.04",
        platform="azure",
        form="virtual_machine",
        os_name="Ubuntu 24.04",
        site="westus2",
        role="worker",
    ),
    _item(
        "az-aks",
        "CI-EST-AZ-CT-01",
        "checkout-aks-api",
        "azure_container",
        "lab:azure:container:checkout-aks-api",
        owner="platform.azure",
        version="1.8.2",
        platform="azure",
        form="container",
        site="westus2",
        image="checkout-aks-api:1.8.2",
        role="app",
    ),
    _item(
        "az-aci",
        "CI-EST-AZ-CT-02",
        "checkout-aci-worker",
        "azure_container",
        "lab:azure:container:checkout-aci-worker",
        owner="platform.azure",
        version="1.8.2",
        platform="azure",
        form="container",
        site="westus2",
        image="checkout-aci-worker:1.8.2",
        role="worker",
    ),
    _item(
        "db-pg",
        "CI-EST-PG",
        "alpha-pg-checkout",
        "database",
        "lab:database:alpha-pg-checkout",
        owner="platform.linux",
        version="16.4",
        platform="linux",
        form="database",
        os_name="PostgreSQL 16.4",
        role="database",
    ),
    _item(
        "net-vlan",
        "CI-EST-NET",
        "lab-phx-app",
        "network",
        "lab:network:lab-phx-app",
        owner="platform",
        version="lab",
        platform="lab",
        form="network",
        role="network",
    ),
)


ESTATE_RELATIONSHIPS: tuple[EstateRel, ...] = (
    _rel("app-prov-biz", "app-checkout", "biz-checkout", "provides_service"),
    _rel("cld-prov-biz", "app-storefront", "biz-checkout", "provides_service"),
    _rel("app-dep-pg", "app-checkout", "db-pg", "depends_on"),
    _rel("app-dep-dir", "app-checkout", "app-directory", "depends_on"),
    _rel("app-dep-bill", "app-checkout", "win-billing", "depends_on"),
    _rel("cld-dep-app", "app-storefront", "app-checkout", "depends_on"),
    _rel("bill-dep-dir", "win-billing", "app-directory", "depends_on"),
    _rel("k8s-has-ns", "cluster-k8s", "ns-checkout", "contains"),
    _rel("ns-has-api", "ns-checkout", "lnx-api", "contains"),
    _rel("ns-has-web", "ns-checkout", "lnx-web", "contains"),
    _rel("ns-has-wrk", "ns-checkout", "lnx-worker", "contains"),
    _rel("api-on-app01", "lnx-api", "lnx-app-01", "runs_on"),
    _rel("web-on-app01", "lnx-web", "lnx-app-01", "runs_on"),
    _rel("wrk-on-app02", "lnx-worker", "lnx-app-02", "runs_on"),
    _rel("api-host-k8s", "lnx-api", "cluster-k8s", "hosted_by"),
    _rel("web-host-k8s", "lnx-web", "cluster-k8s", "hosted_by"),
    _rel("wrk-host-k8s", "lnx-worker", "cluster-k8s", "hosted_by"),
    _rel("api-prov-app", "lnx-api", "app-checkout", "provides_service"),
    _rel("web-prov-app", "lnx-web", "app-checkout", "provides_service"),
    _rel("wrk-prov-app", "lnx-worker", "app-checkout", "provides_service"),
    _rel("pg-on-db01", "db-pg", "lnx-db-01", "runs_on"),
    _rel("app01-to-db", "lnx-app-01", "lnx-db-01", "connects_to"),
    _rel("app02-to-db", "lnx-app-02", "lnx-db-01", "connects_to"),
    _rel("bill-on-iis", "win-billing", "win-iis-01", "runs_on"),
    _rel("rpt-on-iis", "win-report", "win-iis-01", "runs_on"),
    _rel("ad-prov-dir", "win-ad-01", "app-directory", "provides_service"),
    _rel("iis-by-ad", "win-iis-01", "win-ad-01", "managed_by"),
    _rel("iis-to-ad", "win-iis-01", "win-ad-01", "connects_to"),
    _rel("ecs-has-api", "cluster-ecs", "aws-ecs", "contains"),
    _rel("eks-has-web", "cluster-eks", "aws-eks", "contains"),
    _rel("ecs-on-a", "aws-ecs", "aws-ec2-a", "runs_on"),
    _rel("eks-on-b", "aws-eks", "aws-ec2-b", "runs_on"),
    _rel("ecs-host", "aws-ecs", "cluster-ecs", "hosted_by"),
    _rel("eks-host", "aws-eks", "cluster-eks", "hosted_by"),
    _rel("ecs-prov-cld", "aws-ecs", "app-storefront", "provides_service"),
    _rel("eks-prov-cld", "aws-eks", "app-storefront", "provides_service"),
    _rel("ec2a-to-b", "aws-ec2-a", "aws-ec2-b", "connects_to"),
    _rel("aks-has-api", "cluster-aks", "az-aks", "contains"),
    _rel("aks-on-vm1", "az-aks", "az-vm-01", "runs_on"),
    _rel("aci-on-vm2", "az-aci", "az-vm-02", "runs_on"),
    _rel("aks-host", "az-aks", "cluster-aks", "hosted_by"),
    _rel("aks-prov-cld", "az-aks", "app-storefront", "provides_service"),
    _rel("aci-prov-cld", "az-aci", "app-storefront", "provides_service"),
    _rel("az1-to-az2", "az-vm-01", "az-vm-02", "connects_to"),
    _rel("app01-to-net", "lnx-app-01", "net-vlan", "connects_to"),
    _rel("ad-to-net", "win-ad-01", "net-vlan", "connects_to"),
    _rel("ec2a-to-net", "aws-ec2-a", "net-vlan", "connects_to"),
    _rel("az1-to-net", "az-vm-01", "net-vlan", "connects_to"),
    _rel("slice-on-app02", SLICE_WORKLOAD_KEY, "lnx-app-02", "runs_on"),
)


def endpoint_keys() -> set[str]:
    return {item.key for item in ESTATE_ITEMS} | {SLICE_WORKLOAD_KEY}


def missing_endpoints() -> list[str]:
    known = endpoint_keys()
    missing: list[str] = []
    for rel in ESTATE_RELATIONSHIPS:
        if rel.from_key not in known:
            missing.append(rel.from_key)
        if rel.to_key not in known:
            missing.append(rel.to_key)
    return missing


def hierarchical_cycle() -> str | None:
    """Return the relationship type that cycles, if any."""
    graph: dict[str, dict[str, list[str]]] = {}
    for rel in ESTATE_RELATIONSHIPS:
        if rel.rel_type not in HIERARCHICAL_TYPES:
            continue
        graph.setdefault(rel.rel_type, {}).setdefault(rel.from_key, []).append(rel.to_key)

    def _cycles(edges: dict[str, list[str]]) -> bool:
        visiting: set[str] = set()
        visited: set[str] = set()

        def walk(node: str) -> bool:
            if node in visiting:
                return True
            if node in visited:
                return False
            visiting.add(node)
            for nxt in edges.get(node, []):
                if walk(nxt):
                    return True
            visiting.remove(node)
            visited.add(node)
            return False

        return any(walk(node) for node in list(edges))

    for rel_type, edges in graph.items():
        if _cycles(edges):
            return rel_type
    return None
