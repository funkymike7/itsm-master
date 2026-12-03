## Task

The PR **title** must include the task id (example: `ITSM-FOUND-007: …`).
CI path-scope reads the title and rejects files outside `tasks/<id>.yaml`.

## Summary

<!-- What changed and why. -->

## Tests run

<!-- Commands actually executed, pass/fail/skip counts. -->

## Notes

- Protected: `policies/`, execution-coordinator, approvals, real connectors, k8s/helm/terraform.
- Do not start Phase 2 domains from a FOUND task.
