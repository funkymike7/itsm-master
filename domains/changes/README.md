# Changes (Phase 2)

Implementation lives in `apps/api/src/itsm_api/modules/changes` (modular
monolith). This directory marks domain ownership for path-scope.

ITSM-CHG-001: standard/normal/emergency, authorization, validated transitions.
Do not add request/work-order here. The approvals service stays unused.
