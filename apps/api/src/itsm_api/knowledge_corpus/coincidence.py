"""Lab articles whose titles match seeded event and incident summaries.

Synthetic. Not certified runbooks. The shared wording lets the existing
hybrid score clear 50% when the record summary is the search text.
"""

from __future__ import annotations

from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

# Unique open-event and incident summaries in the Alpha lab seed.
SUMMARIES: tuple[str, ...] = (
    "Checkout application error rate",
    "Cloud storefront HTTP 502 from ECS",
    "Lab application JDBC pool saturation",
    "Lab backup job missed its window",
    "Lab change window overlapping the application tier",
    "Lab database query latency",
    "Lab directory bind timeouts",
    "Lab disk usage 91 percent",
    "Lab edge balancer TLS certificate near expiry",
    "Lab monitoring workload memory pressure",
    "Lab OI synthetic probe: probe check failed",
    "Lab replica lag 12 seconds",
    "Lab slice memory pressure",
    "Lab slice prometheus workload: scrape target down",
    "Lab storage A: disk latency above threshold",
    "Lab storage latency on disk pair member A",
    "Lab synthetic login failure",
    "Lab TLS notAfter within 7 days",
    "Lab workload disk usage above 90 percent",
    "alpha-azvm-app-01 CPU saturation",
    "alpha-azvm-app-02 memory pressure",
    "alpha-ec2-checkout-a instance status check failed",
    "alpha-lnx-app-01 run queue saturated",
    "alpha-lnx-app-02: disk await 240ms",
    "alpha-lnx-db-01 disk await 240ms",
    "alpha-pg-checkout too many connections",
    "alpha-win-ad-01 Netlogon 5722",
    "alpha-win-iis-01 application pool recycle 5005",
    "billing-api authentication failures",
    "checkout-aci-worker restart loop",
    "checkout-aci-worker: OOMKilled",
    "checkout-aks-api OOMKilled",
    "checkout-api upstream timeout",
    "checkout-ecs-api task stopped",
    "checkout-eks-web target 5xx",
    "checkout-web HTTP 502 from the API",
    "checkout-worker queue lag",
    "checkout: pod restart budget exhausted",
    "lab-phx-app packet loss",
    "lab-phx-app: packet loss on the app VLAN",
    "report-worker authentication failures",
)


def coincidence_article_id(index: int) -> UUID:
    return uuid5(NAMESPACE_URL, f"itsm:knowledge:coincidence:{index:04d}:alpha")


def coincidence_display_id(index: int) -> str:
    return f"KB-COIN-{index:04d}"


def iter_coincidence_articles() -> list[dict[str, Any]]:
    articles: list[dict[str, Any]] = []
    for index, summary in enumerate(SUMMARIES, start=1):
        articles.append(
            {
                "id": str(coincidence_article_id(index)),
                "display_id": coincidence_display_id(index),
                "title": summary,
                "symptoms": summary,
                "keywords": summary,
                "error_codes": [f"LAB-COIN-{index:04d}"],
                "platform": "lab",
                "version": "lab",
                "impact": summary,
                "hypotheses": [f"Synthetic lab article for: {summary}"],
                "confirmed_cause": "Synthetic lab fixture. Not a certified root cause.",
                "prerequisites": "Lab records only. No live host.",
                "diagnostic_procedure": f"Read the lab record for {summary}.",
                "proposed_resolution": (
                    "Record the lab finding. Do not run a live action from this article."
                ),
                "risks": "Synthetic lab knowledge. Not a certified runbook.",
                "rollback_applicability": "No live change in this lab article.",
                "validation_criteria": (
                    "Published for tenant Alpha and searchable by the record summary."
                ),
                "uncertainty": "Synthetic lab knowledge. Not attested. Not Phase 10.",
                "visibility": "internal",
            }
        )
    return articles
