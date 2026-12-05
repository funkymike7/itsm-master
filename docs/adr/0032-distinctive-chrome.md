# ADR-0032 — Distinctive lab chrome

- **Status:** Accepted (Product UI, ITSM-UI-003, 2026-12-04 America/Phoenix)
- **Context:** ADR-0028/0031 locked IBM Plex, ink navy `#1f4e79`, light
  canvas `#f5f7fa`, no card shadow, and no full-app dark theme. The
  signed-in shell still used a light gray rail under a navy top bar and
  read as generic. The owner asked for more unique color and design on
  this product.
- **Decision:**
  - One accent remains ink navy. Do not add a second brand hue.
  - Signed-in chrome is a **dark labeled sidebar** (`bg-primary`) with
    icon **plus** text. The canvas stays `#f5f7fa`. Page bodies are not
    a dark theme (D129 still out).
  - Brand, tenant, and sign-out live in the rail. Signed-out keeps a
    navy strip on a light page so Sign in stays visible.
  - No chart library, sparklines, or fake metric wall. Home stays
    identity from `GET /me`. Reporting stays tables/text.
  - No Execute control. Not Grafana. OpenAPI stays `0.9.0-phase9`.
    No DDL.
- **Consequences:** Navy moves from the signed-in top bar to the
  labeled rail. Contrast for light type on `#1f4e79` still holds.
  This is not Phase 10.
