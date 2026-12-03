# Approvals (extraction stub)

ITSM-APR-001 runs G8 `authorize_execution` **in-process** in the API
(`apps/api/src/itsm_api/modules/approval`). This directory is reserved so a
separately deployable approvals service stays extractable (ADR-0002).

Do not add a second runtime or Compose service here. `POST /executions`
remains 403 until ITSM-EXE-001.
