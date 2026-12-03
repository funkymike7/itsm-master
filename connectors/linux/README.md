# Linux connector

ITSM-LNX-001: in-memory **mock**. Diagnostics are shaped like restricted
service endpoints (`Get-ITSMUnitStatus`, `Get-ITSMJournal`,
`Get-ITSMProcessSet`). There is no SSH session, no Ansible runtime, no
host subprocess, and no network client.

`execute_approved_action` is compiled out. Seed fixture:
`ci-lab-linux-failure` (degraded, rollback `not_applicable`).

Live Linux reads are a later task. `POST /executions` remains the Phase 5
gated lab mock path and does not target this adapter.
