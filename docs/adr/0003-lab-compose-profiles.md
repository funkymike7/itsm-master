# ADR-0003 — Lab Compose profiles; no GPU

- **Status:** Accepted (D3, 2026-12-02 America/Phoenix; amended ITSM-FIX-001, 2026-12-03 America/Phoenix)
- **Context:** Spec: Compose first; optional services behind profiles; no GPU required.
- **Decision:** Bind all published ports to `127.0.0.1`. No NVIDIA/CUDA images. No Ollama.

  Default-on services match `docker-compose.yml`. Valkey is **not** deployed.

  | Profile | Services | Default |
  | --- | --- | --- |
  | *(none)* | `postgres`, `keycloak`, `rabbitmq`, `api`, `web` | **on** (loopback). Valkey is **not** deployed. |
  | `objects` | SeaweedFS S3 | named, **not in compose YAML** (off) |
  | `obs` | Prometheus, Grafana, Loki | named, **not in compose YAML** (off) |
  | `secrets` | OpenBao | named, **not in compose YAML** (off) |
  | `policy` | OPA | named, **not in compose YAML** (off) |
  | `workflows` | Temporal + UI | named, **not in compose YAML** (off) |
  | `mail` | Mailpit | named, **not in compose YAML** (off) |
  | `connectors` | Env credential **names** for gated R0 live-read. No VMs, no host Docker socket, no unmanaged targets. | **off** (never enabled in default CI; documented in YAML, no extra services) |

- **Consequences:** Default `docker compose up` starts **postgres, keycloak, rabbitmq, api, web** on loopback. Optional profiles stay named here for later phases and stay off. Do not add Valkey, Grafana/`obs`, or SeaweedFS in this ADR. CON-002 documents profile `connectors` and leaves it off.
