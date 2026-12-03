# IBM i connector

ITSM-IBM-001: in-memory **mock**. Diagnostics are shaped like XMLSERVICE
and approved CL reads (`XMLSERVICE.Get-ITSMJobStatus`,
`XMLSERVICE.Get-ITSMMessageQueue`, `XMLSERVICE.Get-ITSMWorkingSet`).
There is no XMLSERVICE network call, no 5250 session, and no password
in this repository.

`execute_approved_action` is compiled out. Seed fixture:
`ci-lab-ibmi-failure` (degraded, rollback `not_applicable`).

Live IBM i reads require owner-provided authorized access (spec §16,
§20). Tests skip with `ibm_i_access_unavailable` unless
`ITSM_LIVE_IBMI=1` **and** an authorized endpoint is present. CON-002
ships an in-process fake live-read adapter; that is **not** XMLSERVICE
certification. This repository does **not** certify IBM i compatibility.
`POST /executions` remains the Phase 5 gated lab mock path and does not
target this adapter.
