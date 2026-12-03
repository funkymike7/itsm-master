# Knowledge

ITSM-KNW-002: grounded drafts and solution review (Phase 4 exit).
Implementation lives in `apps/api/src/itsm_api/modules/knowledge`.

Generate from an investigation with `POST /knowledge/drafts` or
`POST /solutions`. Compatible published hits are recommended instead of
duplicated. Reviews record documentation decisions only — publication is
not execution authorization.

Do not add remediation packages or `authorize_execution` here.
