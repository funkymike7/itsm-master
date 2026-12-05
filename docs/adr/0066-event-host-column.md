# ADR-0066 — Event ids open the event, and the stream has a host column

- **Status:** Accepted (Product UI, ITSM-UI-012, 2026-12-05 America/Phoenix)
- **Context:** ADR-0034 sent an EVT- id to Desk when the correlation group
  had an incident. That incident is the group's record, so it can be a
  different incident than the event the operator clicked. The stream also
  had no host column. The event resource identity is a configuration item
  external id. A `runs_on` relationship points a workload at the virtual
  machine that hosts it.
- **Decision:** An EVT- id opens `/noc?view=stream&event={id}`. The event
  stream has a Host column. The host is the configuration item the event
  is about when that item is a virtual machine, or the virtual machine
  that item runs on. The name links to `/cmdb/{id}`. Group and Desk links
  stay on the group views. OpenAPI stays `0.9.0-phase9`. The lab web stays
  on port 3100.
- **Consequences:** The event id and the host each open their own record.
  This is not Grafana and not Phase 10. IBM i is not certified.
