# Knowledge

ITSM-KNW-001: hybrid retrieval over published articles (FTS + pgvector +
exact error codes). Implementation lives in
`apps/api/src/itsm_api/modules/knowledge`. This directory marks domain
ownership for path-scope.

Create persists a `draft` revision. Lab/devseed may insert `published`
rows directly (D30). Full review lifecycle is KNW-002.

Do not generate drafts from investigations or add `/solutions` here.
