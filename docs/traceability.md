# Spec ↔ task ↔ test traceability

Governing spec: project store `docs/itsm-master-specification.md` (ADRs under
`docs/adr/`). This is a **lab/pilot** matrix, not production evidence and
not ITIL certification. Fixture agreement is not model correctness.

Coverage nodes for spec §17: [`tests/evals/coverage_matrix.yaml`](../tests/evals/coverage_matrix.yaml).
Pilot walkthrough: `tests/integration/test_phase9_pilot.py`.
Phase 9 exit: `tests/integration/test_phase9_exit.py`.

## Spec §16 Phase 9

| Spec §16 bullet | Task | Tests / evidence |
| --- | --- | --- |
| Controlled lab/pilot | `tasks/ITSM-PLT-001.yaml` | `tests/integration/test_phase9_pilot.py` (charter + mocked closed loop) |
| Feedback | `tasks/ITSM-FBK-001.yaml` | `tests/unit/test_feedback_intake.py` |
| Defect fixes | `tasks/ITSM-FIX-001.yaml` | `tests/integration/test_lab_db_reset.py` |
| Packaging | `tasks/ITSM-PKG-001.yaml` | `tests/unit/test_lab_package.py`; CI job `package` |
| Operational documentation | `tasks/ITSM-OPS-001.yaml` | `tests/integration/test_phase9_exit.py`; this file; `docs/runbooks/operations.md` |

OpenAPI `info.version` remains `0.9.0-phase9`. Lab package version matches.

## Spec §17 required scenarios

Every named scenario in `tests/evals/coverage_matrix.yaml` points at a test
node or an explicit `skip_reason`. IBM i live access skips without
`ITSM_LIVE_IBMI=1` and is **not** certification.

Additional Phase 8/9 gates (not a substitute for the matrix):

| Gate | Test / job |
| --- | --- |
| FORCE RLS catalog | `tests/integration/test_rls_catalog.py` |
| 429 / HMAC webhook / 412 | `tests/integration/test_security_hardening.py` |
| SBOM not a stub | `tests/security/test_sbom_stub.py`; `.github/workflows/license.yml` |
| Restore drill | `tests/integration/test_restore_drill.py`; CI job `restore` |
| Lab load | `tests/performance/test_lab_load.py` |
| Accessibility (axe) | `apps/web/tests/a11y.spec.ts`; CI job `web` |
| AI eval harness (mock) | `tests/evals/` |
| R0/R1 execute only; live inventory denied | `tests/integration/test_phase8_exit.py`, `test_phase9_pilot.py`, `test_phase9_exit.py` |

## Deferred (documented, not closed)

- Independent security review (D93, spec §14)
- Production RPO/RTO (D94, spec §20)
- Live / unmanaged-target execute
- Helm / Kubernetes / Terraform (D86)
- Grafana/`obs` processes (D87)
- Live-model eval (D92)
- IBM i certification
- Domain UI workspaces (D91)
- Commercial SKUs (D97)

Do not claim ITIL, IBM i, production security review, or model correctness.
