# ADR-0060 — Lab CMDB device estate

- **Status:** Accepted (Product UI, ITSM-CMDB-003, 2026-12-05 America/Phoenix)
- **Context:** ITSM-CMDB-001 shipped configuration items and adjacency
  relationships with FORCE RLS and the JWT tenant GUC. ITSM-CMDB-002
  (ADR-0059) added `/cmdb` list, create, detail, and edit on that API.
  The lab seed for Tenant Alpha was three slice items. Owner asked for a
  mature inventory of expected device types — Linux, Windows, AWS, and
  Azure, each with virtual machines and containers — and for the
  relationships to be something an operator can look at on the existing
  forms. Execute stays mocked. OpenAPI stays `0.9.0-phase9`. There is
  no Phase 10. IBM i is not certified. This slice does not move the web
  port.
- **Decision:**
  - Extend the `cmdb.items` class check with eight device classes:
    `linux_virtual_machine`, `linux_container`, `windows_virtual_machine`,
    `windows_container`, `aws_virtual_machine`, `aws_container`,
    `azure_virtual_machine`, `azure_container`. The original ten classes
    stay. `ci_class` remains a free string in the frozen OpenAPI file;
    this slice does not rewrite the contract.
  - Seed Tenant Alpha only, source `synthetic_lab`, with services,
    clusters, a namespace, a database, a network, and the eight device
    classes. Relationships use the existing types (`contains`,
    `runs_on`, `hosted_by`, `depends_on`, `provides_service`,
    `managed_by`, `connects_to`). The seeded Prometheus workload runs on
    a Linux virtual machine. Tenant Beta is not given this estate.
  - List, create, and detail forms label those classes. Detail shows
    inbound and outbound relationships by display id, name, and class,
    plus the bounded impact list already on the page. No graph vendor.
    No Grafana. No Execute control. No live cloud API.
  - FORCE RLS and the JWT tenant GUC are unchanged. CIs are still
    flagged stale rather than deleted.
- **Consequences:** Tenant Alpha has a lab estate an operator can open
  from `/cmdb`. Knowledge corpus, execution-coordinator, real
  connectors, and k8s/helm/terraform stay out of this slice. IBM i is
  not certified. Not Phase 10. Production activation needs a separate
  security-reviewed milestone.
