# Events

ITSM-EVT-004: a synthetic alert whose resource identity matches the seeded
workload creates **one** incident for the correlation group. The incident
copies CI/service from CMDB (`service_id` / `configuration_item_id` stay
TEXT; UUID columns are additive), lists related events, and starts SLA
timers from the seeded policy revision. Duplicate fingerprints reuse the
incident. `GET /services/{id}/health` uses open correlated events.
Lab retention is keep-all.
