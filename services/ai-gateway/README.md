# AI gateway (stub)

ITSM-AI-001 ships the provider gateway **in-process** in
`apps/api/src/itsm_api/modules/ai` (ADR-0002, D21). This directory exists so a
later extraction to a separately deployed service stays possible.

Do not add a Compose service, live LLM client, LiteLLM, Ollama, or GPU image
here. Default lab and CI use the deterministic mock provider. Optional profile
`ai` stays off.

The product API is a tenant-scoped invocation log (`POST`/`GET /ai/invocations`),
not a public chat or `POST /ai/complete`. Agents cannot reach managed targets
or `POST /executions`.
