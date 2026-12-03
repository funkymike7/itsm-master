# Connector SDK (Phase 1)

Capability contract and a **mock** adapter only.

`execute_approved_action` is compiled out (`enabled: false`). No adapter in this repository reaches a shell, Docker socket, or cloud credential. `POST /api/v1/executions` returns RFC 9457 `403` with `code: execution_disabled`.
