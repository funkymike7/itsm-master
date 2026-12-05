# Dashboards (Phase 7)

Implementation lives in `apps/api/src/itsm_api/modules/dashboards` (modular
monolith). This directory marks domain ownership for path-scope.

ITSM-DSH-001: tenant-scoped executive reporting API. Compute on read.
No Grafana. Not execute.

ITSM-RPT-001: lab `/reports` product UI and `?include=reports` on
`GET /dashboards/executive`. OpenAPI stays `0.9.0-phase9`.

Do not add improvement here.
