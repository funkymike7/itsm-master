# Connector SDK

ITSM-SDK-001: capability-based **mock** adapter. ITSM-CON-001 adds an
in-process factory (`get_adapter`) that still returns this mock for
`platform=mock` and `mode=mock`. Real platform connectors stay empty.

The mock implements the spec §9 method list against in-memory lab fixtures.
`execute_approved_action` is compiled out (`EXECUTE_ENABLED = False`). Calling
it raises `ExecutionDisabledError`. Unsupported operations raise
`CapabilityUnsupportedError` (RFC 9457 `capability_unsupported` if a later
HTTP layer maps `ConnectorError.as_problem()`).

R0 `simulate` / `collect_diagnostics` read a synthetic workload. They do not
mutate fixtures, open a Docker socket, spawn a subprocess, or call a network
client. `POST /api/v1/executions` remains 403 `execution_disabled`.

Do not add Windows/Linux/Kubernetes/cloud/IBM i adapters here.
`POST /executions` remains the Phase 5 gated lab mock path.
