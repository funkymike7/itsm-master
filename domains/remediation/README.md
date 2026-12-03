# Remediation

Phase 5 governed remediation. Implementation lives in the API modules:

- `automation` — immutable package registry (ITSM-REM-001)
- `policy` — fail-closed in-process evaluator (ITSM-POL-001)
- `approval` — G8 `authorize_execution` decisions (ITSM-APR-001)
- `execution` — gated lab mock runner (ITSM-EXE-001) and G9 validation (ITSM-VAL-001)

Publication approval (`approve_documentation`) is not execution authorization.
`POST /executions` runs only against predefined lab fixtures after gates pass.
Independent validation does not auto-resolve incidents.

Do not add real platform connectors here.
