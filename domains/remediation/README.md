# Remediation

Phase 5 governed remediation. Implementation lives in the API modules:

- `automation` — immutable package registry (ITSM-REM-001)
- `policy` — fail-closed in-process evaluator (ITSM-POL-001)
- `approval` — G8 `authorize_execution` decisions (ITSM-APR-001)
- `execution` — gated in-process lab mock runner (ITSM-EXE-001)

Publication approval (`approve_documentation`) is not execution authorization.
`POST /executions` runs only against predefined lab fixtures after gates pass.
Direct SDK execute without a coordinator grant stays compiled out.

Do not add independent validation or real platform connectors here.
