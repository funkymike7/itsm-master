# Events

ITSM-EVT-002: unique `(tenant_id, source, fingerprint)`. Every delivery
inserts `events.raw`. Normalized rows upsert: newer `observed_at` wins;
equal timestamps prefer `cleared`. A late clear of an unknown fingerprint
is stored as the unique row and applied when a later open arrives with
an earlier or equal `observed_at` (the row stays cleared). Correlation
and incident creation are later tasks. Lab retention is keep-all.
