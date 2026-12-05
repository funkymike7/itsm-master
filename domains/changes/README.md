# Changes (Phase 2)

Implementation lives in `apps/api/src/itsm_api/modules/changes` (modular
monolith). This directory marks domain ownership for path-scope.

ITSM-CHG-001: standard/normal/emergency, authorization, validated transitions.
ITSM-CHG-002: product UI list/create/edit/detail at `/desk/changes` on that API.
Do not add request/work-order here. The approvals service stays unused.
