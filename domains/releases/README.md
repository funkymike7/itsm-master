# Releases (Phase 7)

Implementation lives in `apps/api/src/itsm_api/modules/releases` (modular
monolith). This directory marks domain ownership for path-scope.

ITSM-REL-001: lab release and deployment **records**. Optional same-tenant
change link. `mutated` is always false. Not execute, not CI/CD.

Do not add kubectl, cloud apply, IBM i deploy, or `POST /executions` here.
