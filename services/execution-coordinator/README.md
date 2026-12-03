# Execution coordinator (extraction stub)

ITSM-EXE-001 runs the gated lab mock runner **in-process** in the API
(`apps/api/src/itsm_api/modules/execution`). This directory is reserved so a
separately deployable coordinator stays extractable (ADR-0002, ADR-0009).

Do not add a second runtime or Compose service here. Direct
`MockAdapter.execute_approved_action` without a one-shot coordinator grant
stays compiled out. Independent validation is ITSM-VAL-001.
