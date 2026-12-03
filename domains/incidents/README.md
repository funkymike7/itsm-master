# Incidents

Implementation lives in `apps/api/src/itsm_api/modules/incidents` (modular
monolith). This directory marks domain ownership for path-scope.

ITSM-INC-001: create, search, read, update, validated transitions, audit.

ITSM-MAJ-001: major-incident overlay (commander, cadence, timeline,
communications records, PIR). Overlay is not a new ticket type, not
auto-P1, and not execute authorization. Communications are record-only.

Do not add problem/change/request here.
