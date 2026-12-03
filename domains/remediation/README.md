# Remediation

Phase 5 governed remediation. Implementation lives in the API modules:

- `automation` — immutable package registry (ITSM-REM-001)
- `policy` — fail-closed in-process evaluator (ITSM-POL-001)
- `approval` — G8 `authorize_execution` decisions (ITSM-APR-001)

Publication approval (`approve_documentation`) is not execution authorization.
`POST /executions` remains 403 until the isolated lab runner.

Do not add a runner or real platform connectors here.
