# Kubernetes connector

ITSM-K8S-001: in-memory **mock**. Diagnostics are shaped like scoped
Kubernetes API reads (`core.v1.pods.status`, `core.v1.events.list`,
`metrics.k8s.io.pods`). There is no cluster, kubeconfig, official
Kubernetes client, or Docker socket.

`execute_approved_action` is compiled out. Seed fixture:
`ci-lab-k8s-memory-pressure` (degraded, rollback `not_applicable`).
OpenShift-specific APIs return `capability_unsupported`.

Live cluster reads are a later task. `POST /executions` remains the
Phase 5 gated lab mock path and does not target this adapter.
