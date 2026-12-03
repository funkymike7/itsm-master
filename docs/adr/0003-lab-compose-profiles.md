# ADR-0003 — Lab Compose profiles; no GPU

- **Status:** Accepted (D3, 2026-12-02 America/Phoenix)
- **Context:** Spec: Compose first; optional services behind profiles; no GPU required.
- **Decision:** Bind all published ports to `127.0.0.1`. No NVIDIA/CUDA images. No Ollama.

  | Profile | Services | Default |
  | --- | --- | --- |
  | *(none)* | `api`, `web`, `postgres`, `keycloak`, `rabbitmq`, `valkey` | **on** (web/keycloak/broker in later FOUND tasks) |
  | `objects` | SeaweedFS S3 | off |
  | `obs` | Prometheus, Grafana, Loki | off |
  | `secrets` | OpenBao | off |
  | `policy` | OPA | off |
  | `workflows` | Temporal + UI | off |
  | `mail` | Mailpit | off |
  | `connectors` | Env credential **names** for gated R0 live-read. No VMs, no host Docker socket, no unmanaged targets. | **off** (never enabled in default CI) |

- **Consequences:** FOUND-001 Compose starts **postgres + api only**. Remaining default-profile services are added by their task manifests, still loopback-bound. CON-002 documents profile `connectors` and leaves it off.

