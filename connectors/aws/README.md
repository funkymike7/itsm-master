# AWS connector

ITSM-CLD-001: in-memory **mock**. Candidate integration boundary (spec §9):
AWS Systems Manager, AWS SDK, Kubernetes API.

Default implemented family (D48). Seed fixture `ci-lab-aws-workload`
returns ready R0 diagnostics. `ci-lab-aws-outage` raises retryable
`connector_unavailable` (RFC 9457 503). There is no boto3/botocore client,
no billing or account-wide list call, and no live AWS API.

`execute_approved_action` is compiled out. Live AWS reads are a later
task. `POST /executions` remains the Phase 5 gated lab mock path.
