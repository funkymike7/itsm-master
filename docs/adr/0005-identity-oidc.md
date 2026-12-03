# ADR-0005 — Identity via Keycloak OIDC

- **Status:** Accepted as default (D12 may default; wiring is FOUND-002)
- **Context:** Spec: Keycloak, OIDC/OAuth2, enterprise federation later.
- **Decision:** One lab realm `itsm`. Two synthetic tenants as groups with attribute `tenant_id`. API will validate access tokens against realm JWKS. No local password table as source of truth; `identity.users` is a projection for display names.
- **Consequences:** FOUND-001 seeds projection rows only. `/me` and token validation are FOUND-002.
