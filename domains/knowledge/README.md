# Knowledge

ITSM-KNW-002: grounded drafts and solution review (Phase 4 exit).
Implementation lives in `apps/api/src/itsm_api/modules/knowledge`.

ITSM-KNW-003: 200 synthetic Windows lab articles (`KB-WIN-0001`–
`KB-WIN-0200`) seed into tenant Alpha and appear on `/knowledge`.
Not certified Microsoft runbooks. Other platforms wait.

Generate from an investigation with `POST /knowledge/drafts` or
`POST /solutions`. Compatible published hits are recommended instead of
duplicated. Reviews record documentation decisions only — publication is
not execution authorization.

Do not add remediation packages or `authorize_execution` here.
