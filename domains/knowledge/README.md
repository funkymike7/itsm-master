# Knowledge

ITSM-KNW-002: grounded drafts and solution review (Phase 4 exit).
Implementation lives in `apps/api/src/itsm_api/modules/knowledge`.

ITSM-KNW-003: 200 synthetic Windows lab articles (`KB-WIN-0001`–
`KB-WIN-0200`) seed into tenant Alpha and appear on `/knowledge`.
Not certified Microsoft runbooks.

ITSM-KNW-004: 200 synthetic Linux lab articles (`KB-LNX-0001`–
`KB-LNX-0200`) seed into tenant Alpha. Not certified distro runbooks.

ITSM-KNW-005: 200 synthetic Kubernetes lab articles (`KB-K8S-0001`–
`KB-K8S-0200`) seed into tenant Alpha. Not certified Kubernetes
runbooks.

ITSM-KNW-006: 200 synthetic Network lab articles (`KB-NET-0001`–
`KB-NET-0200`) seed into tenant Alpha. Not certified vendor runbooks.

ITSM-KNW-007: 200 synthetic Database lab articles (`KB-DB-0001`–
`KB-DB-0200`) seed into tenant Alpha. Not certified vendor runbooks.

ITSM-KNW-008: 200 synthetic iSeries lab articles (`KB-ISE-0001`–
`KB-ISE-0200`) seed into tenant Alpha. IBM i is not certified.

ITSM-KNW-009: 200 synthetic Middleware lab articles (`KB-MDW-0001`–
`KB-MDW-0200`) seed into tenant Alpha. Not certified vendor runbooks.

ITSM-KNW-010: 200 synthetic Application lab articles (`KB-APP-0001`–
`KB-APP-0200`) seed into tenant Alpha. Not certified vendor runbooks
and not OI error catalogs.

ITSM-KNW-011: 200 synthetic Azure lab articles (`KB-AZU-0001`–
`KB-AZU-0200`) seed into tenant Alpha. Not certified vendor runbooks
and not OI error catalogs.

ITSM-KNW-012: 200 synthetic AWS lab articles (`KB-AWS-0001`–
`KB-AWS-0200`) seed into tenant Alpha. Not certified vendor runbooks
and not OI error catalogs.

Generate from an investigation with `POST /knowledge/drafts` or
`POST /solutions`. Compatible published hits are recommended instead of
duplicated. Reviews record documentation decisions only — publication is
not execution authorization.

Do not add remediation packages or `authorize_execution` here.
