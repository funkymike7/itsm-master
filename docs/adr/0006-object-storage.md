# ADR-0006 — Object storage: SeaweedFS, not MinIO

- **Status:** Accepted (D5, 2026-12-02 America/Phoenix)
- **Context:** MinIO community edition moved to AGPL-3.0 and was archived in 2026. Garage is also AGPL.
- **Decision:** Lab object store is **SeaweedFS 4.56** on profile `objects`. Do not vendor MinIO server. Attachments are out of Phase 1 scope.
- **Consequences:** FOUND-001 does not start an object store. Bucket convention `tenant/{tenant_id}/…` is reserved.
