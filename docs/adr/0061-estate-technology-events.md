# ADR-0061 — Estate technology events and the class event test

- **Status:** Accepted (Product UI, ITSM-OI-009, 2026-12-05 America/Phoenix)
- **Context:** Tenant Alpha has a lab CMDB of Linux, Windows, AWS, and
  Azure virtual machines and containers (ADR-0060). Root cause and
  impact already rank candidates from event edges and a CMDB snapshot
  (ADR-0052). The lab had no alerts on those device classes, and no way
  in the product UI to post one alert for a chosen class. OpenAPI stays
  `0.9.0-phase9`. Execute stays mocked. There is no Phase 10.
- **Decision:**
  - Seed Tenant Alpha with synthetic_lab alerts whose resource identity
    is the estate item external id. Causal edges run from each platform
    virtual machine to the service or container symptom. Stored root
    cause is a hypothesis or candidate, never confirmed. Impact walks
    the existing relationship types and leaves unknown user counts null.
  - Add a NOC Event test view. The operator picks a configuration class
    from the existing class groups and posts one open alert through
    `POST /api/v1/events`. The alert attaches to an in-service item of
    that class when the tenant has one. Tenant comes from the token.
  - Do not add an RCA route, a live collector, or an Execute control.
    Do not rewrite the OpenAPI file. Do not move the web port.
- **Consequences:** The event stream can show a technology label for
  these alerts. Root Cause and Impact stay on the existing NOC views.
  IBM i is not certified. Not Phase 10.
