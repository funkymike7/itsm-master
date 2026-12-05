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
identification scorecard. Mock LLM only; abstain when unavailable. RCA
and the event graph wait.
