# Connectors

Phase 6 connector registry and gated R0 live-read. Implementation lives in
`itsm_api.modules.connectors` and the shared SDK at `connectors/_sdk`.

ITSM-CON-002 opens `mode=live_read` against authorized **lab** inventory
only. CI uses `FakeTransport` (no sockets). Host comes from `labels.host`.
Unlisted targets are `403 target_not_allowed`. Missing credential refs fail
closed. Azure/GCP/OCI live-read stay unsupported. IBM i live XMLSERVICE
tests skip and are not certification.

`POST /executions` is unchanged: Phase 5 gated lab mock execute only.
Live and unmanaged-target execute stay disabled.
