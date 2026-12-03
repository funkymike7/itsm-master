# Remediation

ITSM-REM-001: immutable package registry. Implementation lives in
`apps/api/src/itsm_api/modules/automation` (schema `automation`).

Register versioned packages with spec §9 files and SHA-256 digests.
Revisions are insert-only. Generated implementation stays an inert draft.
`POST /executions` remains 403.

Do not add the mock SDK, policy evaluator, G8 approvals, or a runner here.
