# Azure connector

ITSM-CLD-001: in-memory **mock**. Candidate integration boundary (spec §9):
Azure management APIs, Kubernetes API.

D48: AWS is the implemented family. This adapter discovers and tests
in-process; R0 diagnostics return honest `capability_unsupported`. There
is no Azure SDK, no billing API, and no live Azure call.

`execute_approved_action` is compiled out. Live Azure reads are a later
task. `POST /executions` remains the Phase 5 gated lab mock path.
