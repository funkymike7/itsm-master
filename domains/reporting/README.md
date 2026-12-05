# Reporting (lab product UI)

Implementation lives in `apps/api/src/itsm_api/modules/reports` (modular
monolith). This directory marks domain ownership for path-scope.

ITSM-RPT-001: lab `/reports` cards and one trend from stored incidents,
SLA timers, events, and Operational Intelligence. FORCE RLS on
`reporting.lab_daily_metrics`. Not Grafana. No graph vendor. Not execute.

Lab `GET /reports` is off the frozen OpenAPI file. Additive include is
`GET /dashboards/executive?include=reports`.
