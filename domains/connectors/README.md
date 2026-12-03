# Connectors

Phase 6 connector registry. Implementation lives in the API module
`itsm_api.modules.connectors` and the shared SDK at `connectors/_sdk`.

ITSM-CON-001 registers adapters and authorized **lab** inventory. The
factory returns the existing in-process mock adapter. Platform trees
(`windows`, `linux`, `kubernetes`, `aws`, `azure`, `gcp`, `oci`, `ibmi`)
stay empty until their tasks.

`POST /executions` is unchanged: Phase 5 gated lab mock execute only.
Live and unmanaged-target execute stay disabled.
