# Intelligence

ITSM-OI-002: the 16 Operational Intelligence error catalogs import as
unpublished **definitions** in schema `intelligence` (draft lifecycle,
Alpha seed). They are not `/knowledge` articles and not Application KB.

`PLATFORM` is a product/component string plus a filename family. It is not
the knowledge UI platform enum. `AUTO_REMEDIATION` is triage metadata
(`NO` / `REVIEW` / `CONDITIONAL`) and never Execute.

IBM i labels in the unix catalog are not certified. OpenAPI stays
`0.9.0-phase9`. No new routes.

ITSM-OI-003 stores append-only `intelligence.assessments` from the
identification scorecard. Mock LLM only; abstain when unavailable.

ITSM-OI-004 stores many-to-many typed event edges in `events.relationships`.
Inverse labels are derived views.

ITSM-OI-005 stores root-cause and impact assessments plus a CMDB topology
snapshot. `events.record_links` is the event-to-ITSM table. Identification
scorecards are not RCA authority.

ITSM-OI-006 stores scheduled agents, knowledge sources, unpublished
proposals with provenance, feedback labels, and shadow replay/calibration.
Agents cannot publish.

ITSM-OI-007 binds high-confidence AUTO_REMEDIATION suggestions to the
existing mocked execute path with required approval, lab target
authorization, independent verification, retry cap, and rollback audit.
Parent recovery and successful mocked execute do not auto-clear children.

ITSM-OI-008 (ADR-0055) is lab hardening: tenant isolation proofs, a
permission matrix, redaction, audit immutability, outbox retry/loop
prevention, `ITSM_OI_ENABLED` rollback, and the operator runbook.
Execute stays mocked. No GPU. Not Phase 10.

ITSM-OI-009 (ADR-0061) seeds Tenant Alpha alerts on the device estate
and adds the NOC Event test dropdown. Alerts are `synthetic_lab`.
Root cause stays unconfirmed. No live collector.
