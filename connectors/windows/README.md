# Windows connector

ITSM-WIN-001: in-memory **mock**. Diagnostics are shaped like constrained
JEA endpoints (`Get-ITSMServiceStatus`, `Get-ITSMWinEvent`,
`Get-ITSMWorkingSet`). There is no WinRM session, no JEA runspace, no
PowerShell subprocess, and no network client.

`execute_approved_action` is compiled out. Seed fixture:
`ci-lab-windows-failure` (degraded, rollback `not_applicable`).

Live Windows reads are a later task. `POST /executions` remains the Phase 5
gated lab mock path and does not target this adapter.
