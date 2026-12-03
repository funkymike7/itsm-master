# Events

ITSM-EVT-003: correlate by bounded CI topology (depth 4), a 900s time
window, and explicit `labels.correlation_key`. Membership is sticky: a
flapping fingerprint reopens the same group and increments `flap_count`
(threshold 3). Maintenance windows (`ci` or `service`) set
`normalized.suppressed` and `maintenance_window_id` without dropping
`events.raw`. A sibling CI with no edge is a separate group and is not
suppressed. Outbox `event.correlated` / `event.cleared`. Incident
creation is a later task. Lab retention is keep-all.
