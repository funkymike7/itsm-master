"""Idempotent lab seed: two synthetic tenants. Run as itsm_migrator (BYPASSRLS)."""

from __future__ import annotations

import json
from uuid import NAMESPACE_URL, UUID, uuid5

import psycopg

from itsm_api.config import get_settings
from itsm_api.db import sqlalchemy_url_to_psycopg
from itsm_api.lab import (
    AST_LAPTOP_DISPLAY,
    AST_LAPTOP_ID,
    AST_LAPTOP_TAG,
    AST_SPARE_DISPLAY,
    AST_SPARE_ID,
    AST_SPARE_TAG,
    KB_BETA_DISPLAY,
    KB_BETA_ID,
    KB_EXACT_DISPLAY,
    KB_EXACT_ERROR_CODE,
    KB_EXACT_ID,
    KB_EXPIRED_DISPLAY,
    KB_EXPIRED_ID,
    KB_NEIGHBOR_DISPLAY,
    KB_NEIGHBOR_ID,
    PKG_R0_BETA_ID,
    PKG_R0_BETA_REVISION_ID,
    PKG_R0_DISPLAY,
    PKG_R0_ID,
    PKG_R0_REVISION_ID,
    PKG_R0_TEMPLATE_DISPLAY,
    PKG_R0_TEMPLATE_ID,
    PLATFORM_ACTOR_ID,
    POL_LAB_BETA_ID,
    POL_LAB_BETA_REVISION_ID,
    POL_LAB_DISPLAY,
    POL_LAB_ID,
    POL_LAB_REVISION_ID,
    SEED_CONNECTOR_KEYS,
    SEED_EVENT_KEYS,
    SEED_INCIDENT_KEYS,
    SEED_OFFERING_KEYS,
    SEED_REQUEST_KEYS,
    SEED_TARGET_KEYS,
    SEED_WINDOW_KEY,
    SLICE_APP_EXTERNAL_ID,
    SLICE_APP_ID,
    SLICE_BUSINESS_EXTERNAL_ID,
    SLICE_BUSINESS_ID,
    SLICE_CALENDAR_ID,
    SLICE_POLICY_ID,
    SLICE_REL_APP_BIZ_ID,
    SLICE_REL_WL_DEP_ID,
    SLICE_REL_WL_PROV_ID,
    SLICE_REVISION_ID,
    SLICE_WORKLOAD_EXTERNAL_ID,
    SLICE_WORKLOAD_ID,
    TENANT_ALPHA_ID,
    TENANT_BETA_ID,
    TENANTS,
    USERS,
)


def _upsert_tenant(conn: psycopg.Connection, tenant: dict[str, object]) -> None:
    tenant_id = tenant["id"]
    assert isinstance(tenant_id, UUID)
    conn.execute(
        """
        INSERT INTO tenant.tenants (
            id, tenant_id, slug, name,
            created_at, created_by, updated_at, updated_by, record_version
        )
        VALUES (
            %(id)s, %(id)s, %(slug)s, %(name)s,
            now(), %(actor)s, now(), %(actor)s, 1
        )
        ON CONFLICT (id) DO UPDATE SET
            name = EXCLUDED.name,
            slug = EXCLUDED.slug,
            updated_at = now(),
            updated_by = EXCLUDED.updated_by,
            record_version = tenant.tenants.record_version + 1
        """,
        {
            "id": tenant_id,
            "slug": tenant["slug"],
            "name": tenant["name"],
            "actor": PLATFORM_ACTOR_ID,
        },
    )
    conn.execute(
        """
        INSERT INTO tenant.settings (
            id, tenant_id, key, value_json,
            created_at, created_by, updated_at, updated_by, record_version
        )
        VALUES (
            %(id)s, %(tenant_id)s, 'display_timezone', '{"timezone": "America/Phoenix"}'::jsonb,
            now(), %(actor)s, now(), %(actor)s, 1
        )
        ON CONFLICT (tenant_id, key) DO NOTHING
        """,
        {
            "id": UUID(int=tenant_id.int ^ 0x10),
            "tenant_id": tenant_id,
            "actor": PLATFORM_ACTOR_ID,
        },
    )


def _upsert_user(conn: psycopg.Connection, user: dict[str, object]) -> None:
    conn.execute(
        """
        INSERT INTO identity.users (
            id, tenant_id, email, display_name, subject,
            created_at, created_by, updated_at, updated_by, record_version
        )
        VALUES (
            %(id)s, %(tenant_id)s, %(email)s, %(display_name)s, %(subject)s,
            now(), %(actor)s, now(), %(actor)s, 1
        )
        ON CONFLICT (id) DO UPDATE SET
            email = EXCLUDED.email,
            display_name = EXCLUDED.display_name,
            subject = EXCLUDED.subject,
            updated_at = now(),
            updated_by = EXCLUDED.updated_by,
            record_version = identity.users.record_version + 1
        """,
        {**user, "actor": PLATFORM_ACTOR_ID},
    )


def _insert_seed_audit(conn: psycopg.Connection, tenant: dict[str, object]) -> None:
    tenant_id = tenant["id"]
    assert isinstance(tenant_id, UUID)
    event_id = uuid5(NAMESPACE_URL, f"itsm:audit:platform.seeded:{tenant_id}")
    conn.execute(
        """
        INSERT INTO audit.events (
            id, tenant_id, actor, action, resource_type, resource_id,
            correlation_id, occurred_at, summary,
            created_at, created_by, record_version
        )
        VALUES (
            %(id)s, %(tenant_id)s, 'platform.seed', 'platform.seeded', 'tenant.tenants',
            %(resource_id)s, NULL, now(), 'Lab tenant seeded',
            now(), %(actor)s, 1
        )
        ON CONFLICT (id) DO NOTHING
        """,
        {
            "id": event_id,
            "tenant_id": tenant_id,
            "resource_id": str(tenant_id),
            "actor": PLATFORM_ACTOR_ID,
        },
    )


def _seed_item(
    conn: psycopg.Connection,
    *,
    item_id: UUID,
    display_id: str,
    name: str,
    ci_class: str,
    external_id: str,
    source: str = "manual",
    environment: str = "lab",
    owner: str = "platform",
    version: str | None = None,
    attributes: dict | None = None,
    confidence: float = 1,
) -> None:
    conn.execute(
        """
        INSERT INTO cmdb.items (
            id, tenant_id, display_id, name, ci_class, source, external_id,
            environment, owner, lifecycle, version, last_seen, confidence,
            reconciliation_status, attributes,
            created_at, created_by, updated_at, updated_by, record_version
        )
        VALUES (
            %(id)s, %(tenant_id)s, %(display_id)s, %(name)s, %(ci_class)s, %(source)s,
            %(external_id)s, %(environment)s, %(owner)s, 'in_service', %(version)s,
            now(), %(confidence)s, 'ok', CAST(%(attributes)s AS jsonb),
            now(), %(actor)s, now(), %(actor)s, 1
        )
        ON CONFLICT (id) DO NOTHING
        """,
        {
            "id": item_id,
            "tenant_id": TENANT_ALPHA_ID,
            "display_id": display_id,
            "name": name,
            "ci_class": ci_class,
            "source": source,
            "external_id": external_id,
            "environment": environment,
            "owner": owner,
            "version": version,
            "confidence": confidence,
            "attributes": json.dumps(attributes or {}),
            "actor": PLATFORM_ACTOR_ID,
        },
    )


def _seed_rel(
    conn: psycopg.Connection,
    *,
    rel_id: UUID,
    display_id: str,
    from_id: UUID,
    to_id: UUID,
    rel_type: str,
    source: str = "manual",
) -> None:
    conn.execute(
        """
        INSERT INTO cmdb.relationships (
            id, tenant_id, display_id, from_item_id, to_item_id, rel_type, source,
            ended_at, created_at, created_by, updated_at, updated_by, record_version
        )
        VALUES (
            %(id)s, %(tenant_id)s, %(display_id)s, %(from_id)s, %(to_id)s, %(rel_type)s,
            %(source)s, NULL, now(), %(actor)s, now(), %(actor)s, 1
        )
        ON CONFLICT (id) DO NOTHING
        """,
        {
            "id": rel_id,
            "tenant_id": TENANT_ALPHA_ID,
            "display_id": display_id,
            "from_id": from_id,
            "to_id": to_id,
            "rel_type": rel_type,
            "source": source,
            "actor": PLATFORM_ACTOR_ID,
        },
    )


def _seed_asset(
    conn: psycopg.Connection,
    *,
    asset_id: UUID,
    display_id: str,
    name: str,
    asset_tag: str,
    lifecycle: str,
    configuration_item_id: UUID | None,
) -> None:
    conn.execute(
        """
        INSERT INTO cmdb.assets (
            id, tenant_id, display_id, name, asset_tag, owner, cost_center,
            lifecycle, configuration_item_id, acquired_on, warranty_until, notes,
            created_at, created_by, updated_at, updated_by, record_version
        )
        VALUES (
            %(id)s, %(tenant_id)s, %(display_id)s, %(name)s, %(asset_tag)s,
            'platform', 'lab', %(lifecycle)s, %(ci_id)s, NULL, NULL, NULL,
            now(), %(actor)s, now(), %(actor)s, 1
        )
        ON CONFLICT (id) DO NOTHING
        """,
        {
            "id": asset_id,
            "tenant_id": TENANT_ALPHA_ID,
            "display_id": display_id,
            "name": name,
            "asset_tag": asset_tag,
            "lifecycle": lifecycle,
            "ci_id": configuration_item_id,
            "actor": PLATFORM_ACTOR_ID,
        },
    )


def _seed_alpha_assets(conn: psycopg.Connection) -> None:
    """Synthetic lab assets for tenant-alpha only. Not CIs."""
    _seed_asset(
        conn,
        asset_id=AST_LAPTOP_ID,
        display_id=AST_LAPTOP_DISPLAY,
        name="Lab laptop",
        asset_tag=AST_LAPTOP_TAG,
        lifecycle="in_use",
        configuration_item_id=SLICE_WORKLOAD_ID,
    )
    _seed_asset(
        conn,
        asset_id=AST_SPARE_ID,
        display_id=AST_SPARE_DISPLAY,
        name="Lab spare kit",
        asset_tag=AST_SPARE_TAG,
        lifecycle="ordered",
        configuration_item_id=None,
    )


def _seed_alpha_slice(conn: psycopg.Connection) -> None:
    """Business service → application service → workload, plus SLA revision (alpha)."""
    _seed_item(
        conn,
        item_id=SLICE_BUSINESS_ID,
        display_id="CI-SLICE-BIZ",
        name="Lab slice monitoring",
        ci_class="business_service",
        external_id=SLICE_BUSINESS_EXTERNAL_ID,
    )
    _seed_item(
        conn,
        item_id=SLICE_APP_ID,
        display_id="CI-SLICE-APP",
        name="Lab slice prometheus",
        ci_class="application_service",
        external_id=SLICE_APP_EXTERNAL_ID,
    )
    _seed_item(
        conn,
        item_id=SLICE_WORKLOAD_ID,
        display_id="CI-SLICE-WL",
        name="Lab slice prometheus workload",
        ci_class="workload",
        external_id=SLICE_WORKLOAD_EXTERNAL_ID,
    )
    _seed_rel(
        conn,
        rel_id=SLICE_REL_APP_BIZ_ID,
        display_id="REL-SLICE-APP-BIZ",
        from_id=SLICE_APP_ID,
        to_id=SLICE_BUSINESS_ID,
        rel_type="depends_on",
    )
    _seed_rel(
        conn,
        rel_id=SLICE_REL_WL_PROV_ID,
        display_id="REL-SLICE-WL-PROV",
        from_id=SLICE_WORKLOAD_ID,
        to_id=SLICE_APP_ID,
        rel_type="provides_service",
    )
    _seed_rel(
        conn,
        rel_id=SLICE_REL_WL_DEP_ID,
        display_id="REL-SLICE-WL-DEP",
        from_id=SLICE_WORKLOAD_ID,
        to_id=SLICE_APP_ID,
        rel_type="depends_on",
    )
    conn.execute(
        """
        INSERT INTO sla.calendars (
            id, tenant_id, display_id, name, timezone, weekly, holidays,
            created_at, created_by, updated_at, updated_by, record_version
        )
        VALUES (
            %(id)s, %(tenant_id)s, 'CAL-SLICE', 'Lab slice 24x7', 'America/Phoenix',
            '{}'::jsonb, '[]'::jsonb, now(), %(actor)s, now(), %(actor)s, 1
        )
        ON CONFLICT (id) DO NOTHING
        """,
        {"id": SLICE_CALENDAR_ID, "tenant_id": TENANT_ALPHA_ID, "actor": PLATFORM_ACTOR_ID},
    )
    conn.execute(
        """
        INSERT INTO sla.policies (
            id, tenant_id, display_id, name, service_id, calendar_id, current_revision,
            created_at, created_by, updated_at, updated_by, record_version
        )
        VALUES (
            %(id)s, %(tenant_id)s, 'POL-SLICE', 'Lab slice monitoring SLA',
            %(service_id)s, %(calendar_id)s, 1,
            now(), %(actor)s, now(), %(actor)s, 1
        )
        ON CONFLICT (id) DO NOTHING
        """,
        {
            "id": SLICE_POLICY_ID,
            "tenant_id": TENANT_ALPHA_ID,
            "service_id": SLICE_BUSINESS_EXTERNAL_ID,
            "calendar_id": SLICE_CALENDAR_ID,
            "actor": PLATFORM_ACTOR_ID,
        },
    )
    conn.execute(
        """
        INSERT INTO sla.policy_revisions (
            id, tenant_id, policy_id, revision, targets, pause_rules, escalation,
            created_at, created_by
        )
        VALUES (
            %(id)s, %(tenant_id)s, %(policy_id)s, 1,
            %(targets)s::jsonb, %(pause)s::jsonb, '{}'::jsonb, now(), %(actor)s
        )
        ON CONFLICT (id) DO NOTHING
        """,
        {
            "id": SLICE_REVISION_ID,
            "tenant_id": TENANT_ALPHA_ID,
            "policy_id": SLICE_POLICY_ID,
            "targets": json.dumps(
                {
                    "P1": {"response_minutes": 15, "restore_minutes": 60},
                    "P2": {"response_minutes": 30, "restore_minutes": 240},
                }
            ),
            "pause": json.dumps(
                {
                    "states": [
                        "pending_customer",
                        "pending_vendor",
                        "pending_change",
                        "pending_approval",
                    ]
                }
            ),
            "actor": PLATFORM_ACTOR_ID,
        },
    )


def _as_sqlalchemy(url: str) -> str:
    if "+psycopg" in url:
        return url
    return url.replace("postgresql://", "postgresql+psycopg://", 1)


def _seed_alpha_estate(conn: psycopg.Connection) -> None:
    """Linux, Windows, AWS, and Azure VMs and containers for Tenant Alpha only."""
    from itsm_api.modules.cmdb.estate import (
        ESTATE_ITEMS,
        ESTATE_RELATIONSHIPS,
        SLICE_WORKLOAD_KEY,
        item_id,
        rel_id,
    )

    for item in ESTATE_ITEMS:
        _seed_item(
            conn,
            item_id=item_id(item.key),
            display_id=item.display_id,
            name=item.name,
            ci_class=item.ci_class,
            external_id=item.external_id,
            source="synthetic_lab",
            owner=item.owner,
            version=item.version,
            attributes=item.attributes,
            confidence=0.9,
        )
    ids = {item.key: item_id(item.key) for item in ESTATE_ITEMS}
    ids[SLICE_WORKLOAD_KEY] = SLICE_WORKLOAD_ID
    for rel in ESTATE_RELATIONSHIPS:
        _seed_rel(
            conn,
            rel_id=rel_id(rel.key),
            display_id=rel.display_id,
            from_id=ids[rel.from_key],
            to_id=ids[rel.to_key],
            rel_type=rel.rel_type,
            source="synthetic_lab",
        )


def _seed_knowledge(sa_url: str) -> None:
    from sqlalchemy import create_engine

    from itsm_api.modules.knowledge.service import create_article, get_article

    articles = (
        (
            TENANT_ALPHA_ID,
            KB_EXACT_ID,
            KB_EXACT_DISPLAY,
            {
                "title": "TLS certificate expired on the edge balancer",
                "symptoms": "browser warns NET::ERR_CERT_DATE_INVALID after a silent expiry",
                "keywords": "certificate tls expiry",
                "diagnostic_procedure": "Inspect the balancer certificate notAfter date",
                "error_codes": [KB_EXACT_ERROR_CODE],
                "platform": "linux",
                "version": "1.0",
            },
        ),
        (
            TENANT_ALPHA_ID,
            KB_NEIGHBOR_ID,
            KB_NEIGHBOR_DISPLAY,
            {
                "title": "Memory pressure in the lab cluster",
                "symptoms": "pods restart under memory pressure in cluster",
                "keywords": "memory pressure cluster",
                "diagnostic_procedure": "Check node memory and cgroup limits",
                "error_codes": ["OOM-99"],
                "platform": "linux",
                "version": "1.0",
            },
        ),
        (
            TENANT_ALPHA_ID,
            KB_EXPIRED_ID,
            KB_EXPIRED_DISPLAY,
            {
                "title": "Retired floppy backup runbook",
                "symptoms": "legacy backup job cannot find the drive",
                "keywords": "backup floppy",
                "error_codes": [KB_EXACT_ERROR_CODE],
                "platform": "linux",
                "expiry": "2020-01-01T00:00:00+00:00",
            },
        ),
        (
            TENANT_BETA_ID,
            KB_BETA_ID,
            KB_BETA_DISPLAY,
            {
                "title": "Memory pressure in the lab cluster",
                "symptoms": "pods restart under memory pressure in cluster",
                "keywords": "memory pressure cluster",
                "error_codes": [KB_EXACT_ERROR_CODE],
                "platform": "linux",
            },
        ),
    )
    engine = create_engine(_as_sqlalchemy(sa_url))
    with engine.begin() as conn:
        for tenant_id, article_id, display_id, body in articles:
            if get_article(conn, tenant_id, article_id) is not None:
                continue
            payload = dict(body)
            payload["id"] = str(article_id)
            payload["display_id"] = display_id
            create_article(
                conn,
                tenant_id=tenant_id,
                actor="platform.seed",
                body=payload,
                idempotency_key=None,
                correlation_id=None,
                lab_published=True,
            )
        from itsm_api.knowledge_corpus.application import iter_application_articles
        from itsm_api.knowledge_corpus.coincidence import iter_coincidence_articles
        from itsm_api.knowledge_corpus.aws import iter_aws_articles
        from itsm_api.knowledge_corpus.azure import iter_azure_articles
        from itsm_api.knowledge_corpus.database import iter_database_articles
        from itsm_api.knowledge_corpus.iseries import iter_iseries_articles
        from itsm_api.knowledge_corpus.kubernetes import iter_kubernetes_articles
        from itsm_api.knowledge_corpus.linux import iter_linux_articles
        from itsm_api.knowledge_corpus.middleware import iter_middleware_articles
        from itsm_api.knowledge_corpus.network import iter_network_articles
        from itsm_api.knowledge_corpus.windows import iter_windows_articles

        for payload in (
            *iter_windows_articles(),
            *iter_linux_articles(),
            *iter_kubernetes_articles(),
            *iter_network_articles(),
            *iter_database_articles(),
            *iter_iseries_articles(),
            *iter_middleware_articles(),
            *iter_application_articles(),
            *iter_azure_articles(),
            *iter_aws_articles(),
            *iter_coincidence_articles(),
        ):
            article_id = UUID(payload["id"])
            if get_article(conn, TENANT_ALPHA_ID, article_id) is not None:
                continue
            create_article(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor="platform.seed",
                body=payload,
                idempotency_key=None,
                correlation_id=None,
                lab_published=True,
            )


def _seed_oi_definitions(sa_url: str) -> None:
    """Unpublished OI catalogs for Alpha. Not knowledge articles."""
    from sqlalchemy import create_engine

    from itsm_api.modules.intelligence.import_catalog import import_catalogs

    engine = create_engine(_as_sqlalchemy(sa_url))
    with engine.begin() as conn:
        import_catalogs(conn, TENANT_ALPHA_ID, actor="platform.seed")


def _seed_packages(sa_url: str) -> None:
    from sqlalchemy import create_engine

    from itsm_api.modules.automation.service import create_package, get_package
    from itsm_api.modules.automation.types import r0_lab_body

    engine = create_engine(_as_sqlalchemy(sa_url))
    seeds = (
        (
            TENANT_ALPHA_ID,
            PKG_R0_ID,
            PKG_R0_REVISION_ID,
            "Read-only lab workload status, resource metrics, and event retrieval.\n",
            "R0 lab workload status",
            PKG_R0_TEMPLATE_ID,
            PKG_R0_TEMPLATE_DISPLAY,
        ),
        (
            TENANT_BETA_ID,
            PKG_R0_BETA_ID,
            PKG_R0_BETA_REVISION_ID,
            "Beta tenant copy of the read-only lab workload status template.\n",
            None,
            None,
            None,
        ),
    )
    with engine.begin() as conn:
        for (
            tenant_id,
            package_id,
            revision_id,
            documentation,
            template_name,
            template_id,
            template_display,
        ) in seeds:
            if get_package(conn, tenant_id, package_id) is not None:
                continue
            body = r0_lab_body(documentation=documentation, display_id=PKG_R0_DISPLAY)
            body["id"] = str(package_id)
            create_package(
                conn,
                tenant_id=tenant_id,
                actor="platform.seed",
                body=body,
                idempotency_key=None,
                correlation_id=None,
                lifecycle="approved_template" if template_name else "draft",
                package_id=package_id,
                revision_id=revision_id,
                template_name=template_name,
                template_id=template_id,
                template_display_id=template_display,
            )


def _seed_policies(sa_url: str) -> None:
    from sqlalchemy import create_engine

    from itsm_api.modules.policy.service import seed_lab_policies

    engine = create_engine(_as_sqlalchemy(sa_url))
    with engine.begin() as conn:
        seed_lab_policies(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            policy_id=POL_LAB_ID,
            revision_id=POL_LAB_REVISION_ID,
            display_id=POL_LAB_DISPLAY,
        )
        seed_lab_policies(
            conn,
            tenant_id=TENANT_BETA_ID,
            policy_id=POL_LAB_BETA_ID,
            revision_id=POL_LAB_BETA_REVISION_ID,
            display_id=POL_LAB_DISPLAY,
        )


LAB_FORM_DOCUMENT = {
    "type": "object",
    "required": ["workload"],
    "properties": {
        "workload": {"type": "string", "enum": ["ci-lab-workload", "lab-win-alpha"]},
        "notes": {"type": "string", "maxLength": 120},
    },
}


def _seed_demo_records(sa_url: str) -> None:
    """Synthetic records for live desk, NOC, catalog, and admin screens."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import create_engine

    from itsm_api.modules.catalog.service import create_offering
    from itsm_api.modules.connectors.service import (
        create_connector,
        create_target,
        find_connector_idempotency,
        find_target_idempotency,
    )
    from itsm_api.modules.events.correlate import create_window
    from itsm_api.modules.events.service import ingest_event
    from itsm_api.modules.forms.service import (
        create_revision,
        find_form_idempotency,
        get_revision_by_id,
        publish_revision,
    )
    from itsm_api.modules.incidents.service import create_incident
    from itsm_api.modules.requests.service import create_request

    incidents = (
        (
            TENANT_ALPHA_ID,
            SEED_INCIDENT_KEYS[0],
            {
                "summary": "Lab monitoring workload memory pressure",
                "source": "monitoring",
                "impact": "high",
                "urgency": "high",
                "service_id": SLICE_BUSINESS_EXTERNAL_ID,
                "description": "Synthetic lab incident. Not a customer record.",
            },
        ),
        (
            TENANT_ALPHA_ID,
            SEED_INCIDENT_KEYS[1],
            {
                "summary": "Lab edge balancer TLS certificate near expiry",
                "source": "monitoring",
                "impact": "medium",
                "urgency": "high",
                "service_id": SLICE_APP_EXTERNAL_ID,
            },
        ),
        (
            TENANT_ALPHA_ID,
            SEED_INCIDENT_KEYS[2],
            {
                "summary": "Lab workload disk usage above 90 percent",
                "source": "monitoring",
                "impact": "medium",
                "urgency": "medium",
                "service_id": SLICE_WORKLOAD_EXTERNAL_ID,
            },
        ),
        (
            TENANT_ALPHA_ID,
            SEED_INCIDENT_KEYS[3],
            {
                "summary": "Lab backup job missed its window",
                "source": "user",
                "impact": "low",
                "urgency": "medium",
                "service_id": SLICE_BUSINESS_EXTERNAL_ID,
            },
        ),
        (
            TENANT_BETA_ID,
            SEED_INCIDENT_KEYS[4],
            {
                "summary": "Lab beta queue depth rising",
                "source": "monitoring",
                "impact": "high",
                "urgency": "medium",
                "service_id": "svc-lab-beta",
            },
        ),
        (
            TENANT_BETA_ID,
            SEED_INCIDENT_KEYS[5],
            {
                "summary": "Lab beta mail relay deferred",
                "source": "user",
                "impact": "low",
                "urgency": "low",
                "service_id": "svc-lab-beta",
            },
        ),
    )
    events = (
        (
            TENANT_ALPHA_ID,
            SEED_EVENT_KEYS[0],
            {
                "source": "synthetic_lab",
                "external_id": "lab-alert-memory",
                "event_class": "alert",
                "severity": "critical",
                "status": "open",
                "summary": "Lab slice memory pressure",
                "resource": {
                    "identity": SLICE_WORKLOAD_EXTERNAL_ID,
                    "service_id": SLICE_BUSINESS_EXTERNAL_ID,
                },
                "labels": {"cluster": "lab"},
                "metrics": {"memory_pct": 97},
            },
        ),
        (
            TENANT_ALPHA_ID,
            SEED_EVENT_KEYS[1],
            {
                "source": "synthetic_lab",
                "external_id": "lab-alert-tls",
                "event_class": "alert",
                "severity": "major",
                "status": "open",
                "summary": "Lab TLS notAfter within 7 days",
                "resource": {
                    "identity": SLICE_APP_EXTERNAL_ID,
                    "service_id": SLICE_APP_EXTERNAL_ID,
                },
            },
        ),
        (
            TENANT_ALPHA_ID,
            SEED_EVENT_KEYS[2],
            {
                "source": "synthetic_lab",
                "external_id": "lab-alert-disk",
                "event_class": "alert",
                "severity": "minor",
                "status": "open",
                "summary": "Lab disk usage 91 percent",
                "resource": {
                    "identity": SLICE_WORKLOAD_EXTERNAL_ID,
                    "service_id": SLICE_WORKLOAD_EXTERNAL_ID,
                },
            },
        ),
        (
            TENANT_ALPHA_ID,
            SEED_EVENT_KEYS[3],
            {
                "source": "synthetic_lab",
                "external_id": "lab-alert-cleared",
                "event_class": "alert",
                "severity": "warning",
                "status": "cleared",
                "summary": "Lab scrape recovered",
                "resource": {"identity": "ci-lab-scrape", "service_id": SLICE_APP_EXTERNAL_ID},
            },
        ),
        (
            TENANT_ALPHA_ID,
            SEED_EVENT_KEYS[4],
            {
                "source": "synthetic_lab",
                "external_id": "lab-alert-warning",
                "event_class": "alert",
                "severity": "warning",
                "status": "open",
                "summary": "Lab replica lag 12 seconds",
                "resource": {"identity": "ci-lab-db", "service_id": SLICE_BUSINESS_EXTERNAL_ID},
            },
        ),
        (
            TENANT_BETA_ID,
            SEED_EVENT_KEYS[5],
            {
                "source": "synthetic_lab",
                "external_id": "lab-beta-queue",
                "event_class": "alert",
                "severity": "critical",
                "status": "open",
                "summary": "Lab beta queue depth",
                "resource": {"identity": "ci-lab-beta-queue", "service_id": "svc-lab-beta"},
            },
        ),
        (
            TENANT_BETA_ID,
            SEED_EVENT_KEYS[6],
            {
                "source": "synthetic_lab",
                "external_id": "lab-beta-mail",
                "event_class": "alert",
                "severity": "minor",
                "status": "open",
                "summary": "Lab beta mail deferred",
                "resource": {"identity": "ci-lab-beta-mail", "service_id": "svc-lab-beta"},
            },
        ),
    )
    offerings = (
        (
            TENANT_ALPHA_ID,
            SEED_OFFERING_KEYS[0],
            SEED_REQUEST_KEYS[0],
            {
                "name": "Lab monitoring onboarding",
                "description": "Synthetic offering for scrape access. Not a customer catalog.",
                "owner": "platform",
                "sla_target": "3 business days",
                "requires_approval": False,
                "fulfillment_workflow": {"tasks": [{"summary": "Create scrape config"}]},
            },
            {"workload": "ci-lab-workload", "notes": "Alpha lab scrape"},
            "Onboard lab scrape for Tenant Alpha",
        ),
        (
            TENANT_ALPHA_ID,
            SEED_OFFERING_KEYS[1],
            SEED_REQUEST_KEYS[1],
            {
                "name": "Lab workstation access",
                "description": "Synthetic privileged access request for the lab.",
                "owner": "platform",
                "sla_target": "1 business day",
                "requires_approval": False,
                "fulfillment_workflow": {"tasks": [{"summary": "Grant lab group"}]},
            },
            {"workload": "lab-win-alpha", "notes": "Alpha lab workstation"},
            "Grant lab workstation access",
        ),
        (
            TENANT_BETA_ID,
            SEED_OFFERING_KEYS[2],
            SEED_REQUEST_KEYS[2],
            {
                "name": "Lab monitoring onboarding",
                "description": "Beta copy of the synthetic monitoring offering.",
                "owner": "platform",
                "sla_target": "3 business days",
                "requires_approval": False,
                "fulfillment_workflow": {"tasks": [{"summary": "Create scrape config"}]},
            },
            {"workload": "ci-lab-workload", "notes": "Beta lab scrape"},
            "Onboard lab scrape for Tenant Beta",
        ),
    )
    connectors = (
        (TENANT_ALPHA_ID, SEED_CONNECTOR_KEYS[0], "linux"),
        (TENANT_ALPHA_ID, SEED_CONNECTOR_KEYS[1], "windows"),
        (TENANT_ALPHA_ID, SEED_CONNECTOR_KEYS[2], "kubernetes"),
        (TENANT_BETA_ID, SEED_CONNECTOR_KEYS[3], "linux"),
    )

    engine = create_engine(_as_sqlalchemy(sa_url))
    with engine.begin() as conn:
        for tenant_id, key, body in incidents:
            create_incident(
                conn,
                tenant_id=tenant_id,
                actor="platform.seed",
                body=body,
                idempotency_key=key,
            )
        for tenant_id, key, body in events:
            ingest_event(
                conn,
                tenant_id=tenant_id,
                actor="platform.seed",
                body=body,
                idempotency_key=key,
            )
        now = datetime.now(UTC)
        create_window(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor="platform.seed",
            body={
                "scope_type": "service",
                "scope_id": SLICE_BUSINESS_EXTERNAL_ID,
                "starts_at": (now - timedelta(hours=1)).isoformat(),
                "ends_at": (now + timedelta(hours=4)).isoformat(),
                "reason": "Synthetic lab maintenance window",
            },
            idempotency_key=SEED_WINDOW_KEY,
        )
        for tenant_id, off_key, req_key, off_body, form_values, summary in offerings:
            offering = create_offering(
                conn,
                tenant_id=tenant_id,
                actor="platform.seed",
                body=off_body,
                idempotency_key=off_key,
            )
            offering_id = UUID(str(offering["id"]))
            form_key = f"{off_key}-form"
            prior_form = find_form_idempotency(conn, tenant_id, form_key)
            if prior_form is None:
                revision = create_revision(
                    conn,
                    tenant_id=tenant_id,
                    offering_id=offering_id,
                    actor="platform.seed",
                    body={"document": LAB_FORM_DOCUMENT},
                    idempotency_key=form_key,
                    correlation_id=None,
                )
            else:
                revision = get_revision_by_id(conn, tenant_id, UUID(str(prior_form)))
                assert revision is not None
            publish_revision(
                conn,
                tenant_id=tenant_id,
                offering_id=offering_id,
                revision=int(revision["revision"]),
                actor="platform.seed",
                correlation_id=None,
            )
            create_request(
                conn,
                tenant_id=tenant_id,
                actor="platform.seed",
                body={
                    "summary": summary,
                    "offering_id": offering["id"],
                    "form_values": form_values,
                },
                idempotency_key=req_key,
            )
        linux_by_tenant: dict[UUID, str] = {}
        for tenant_id, key, platform in connectors:
            connector = find_connector_idempotency(conn, tenant_id, key)
            if connector is None:
                connector = create_connector(
                    conn,
                    tenant_id=tenant_id,
                    actor="platform.seed",
                    body={"platform": platform, "mode": "mock"},
                    idempotency_key=key,
                    correlation_id=None,
                )
            if platform == "linux":
                linux_by_tenant[tenant_id] = connector["id"]
        targets = (
            (TENANT_ALPHA_ID, SEED_TARGET_KEYS[0], "lab-linux-alpha"),
            (TENANT_BETA_ID, SEED_TARGET_KEYS[1], "lab-linux-beta"),
        )
        for tenant_id, key, target_id in targets:
            if find_target_idempotency(conn, tenant_id, key) is not None:
                continue
            create_target(
                conn,
                tenant_id=tenant_id,
                actor="platform.seed",
                body={
                    "target_id": target_id,
                    "environment": "lab",
                    "connector_id": linux_by_tenant[tenant_id],
                    "platform": "linux",
                    "labels": {"role": "lab"},
                },
                idempotency_key=key,
                correlation_id=None,
            )


def _seed_oi_event_graph(sa_url: str) -> None:
    """Lab many-to-many edges and multi-group membership. Not RCA."""
    from sqlalchemy import create_engine, text

    from itsm_api.modules.events.graph import (
        EDGE_TYPES,
        GraphValidationError,
        add_graph_group_member,
        canonicalize_endpoints,
        create_graph_group,
        create_relationship,
        find_live_edge,
    )
    from itsm_api.tenancy import set_tenant_guc

    engine = create_engine(_as_sqlalchemy(sa_url))
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        rows = conn.execute(
            text(
                """
                SELECT id, external_id
                FROM events.normalized
                WHERE tenant_id = :tenant_id AND source = 'synthetic_lab'
                """
            ),
            {"tenant_id": TENANT_ALPHA_ID},
        ).fetchall()
        by_ext = {row.external_id: row.id for row in rows}
        disk = by_ext.get("lab-alert-disk")
        memory = by_ext.get("lab-alert-memory")
        warning = by_ext.get("lab-alert-warning")
        tls = by_ext.get("lab-alert-tls")
        cleared = by_ext.get("lab-alert-cleared")
        if None in (disk, memory, warning, tls, cleared):
            return

        def _edge(source_id, target_id, relationship_type: str) -> None:
            spec = EDGE_TYPES[relationship_type]
            source_id, target_id = canonicalize_endpoints(source_id, target_id, spec)
            if find_live_edge(conn, TENANT_ALPHA_ID, source_id, target_id, relationship_type):
                return
            try:
                create_relationship(
                    conn,
                    tenant_id=TENANT_ALPHA_ID,
                    actor="platform.seed",
                    body={
                        "source_event_id": source_id,
                        "target_event_id": target_id,
                        "relationship_type": relationship_type,
                        "status": "ACTIVE",
                        "creation_method": "SEED",
                    },
                )
            except GraphValidationError as exc:
                if getattr(exc, "code", "") == "duplicate_live_edge":
                    return
                raise

        _edge(disk, memory, "PARENT_OF")
        _edge(disk, memory, "CAUSES")
        _edge(memory, warning, "CORRELATED_WITH")
        _edge(cleared, tls, "RECOVERY_OF")

        existing = conn.execute(
            text(
                """
                SELECT label FROM events.graph_groups
                WHERE tenant_id = :tenant_id
                  AND label IN ('lab disk-memory', 'lab tls-recovery')
                """
            ),
            {"tenant_id": TENANT_ALPHA_ID},
        ).fetchall()
        labels = {row.label for row in existing}
        if "lab disk-memory" not in labels:
            disk_group = create_graph_group(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor="platform.seed",
                body={"label": "lab disk-memory"},
            )
            add_graph_group_member(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                group_id=UUID(disk_group["id"]),
                event_id=disk,
                actor="platform.seed",
            )
            add_graph_group_member(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                group_id=UUID(disk_group["id"]),
                event_id=memory,
                actor="platform.seed",
            )
        if "lab tls-recovery" not in labels:
            tls_group = create_graph_group(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor="platform.seed",
                body={"label": "lab tls-recovery"},
            )
            add_graph_group_member(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                group_id=UUID(tls_group["id"]),
                event_id=memory,
                actor="platform.seed",
            )
            add_graph_group_member(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                group_id=UUID(tls_group["id"]),
                event_id=tls,
                actor="platform.seed",
            )
            add_graph_group_member(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                group_id=UUID(tls_group["id"]),
                event_id=cleared,
                actor="platform.seed",
            )


def _seed_oi_rca_impact(sa_url: str) -> None:
    """Lab storage→database→app→synthetic chain, redundancy, and ITSM links."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import create_engine, text

    from itsm_api.modules.changes.service import create_change
    from itsm_api.modules.cmdb.service import create_item, create_relationship
    from itsm_api.modules.cmdb.types import DuplicateIdentityError
    from itsm_api.modules.events.graph import (
        EDGE_TYPES,
        GraphValidationError,
        canonicalize_endpoints,
        find_live_edge,
    )
    from itsm_api.modules.events.graph import (
        create_relationship as create_event_edge,
    )
    from itsm_api.modules.events.links import upsert_record_link
    from itsm_api.modules.events.service import ingest_event
    from itsm_api.modules.intelligence.impact import assess_impact, latest_impact_for_event
    from itsm_api.modules.intelligence.rca import assess_root_cause, latest_rca_for_event
    from itsm_api.modules.problems.service import create_problem
    from itsm_api.tenancy import set_tenant_guc

    engine = create_engine(_as_sqlalchemy(sa_url))
    actor = "platform.seed"
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)

        def _ci(external_id: str, name: str, ci_class: str, attributes: dict) -> dict:
            try:
                return create_item(
                    conn,
                    tenant_id=TENANT_ALPHA_ID,
                    actor=actor,
                    body={
                        "name": name,
                        "ci_class": ci_class,
                        "source": "synthetic_lab",
                        "external_id": external_id,
                        "lifecycle": "in_service",
                        "attributes": attributes,
                    },
                    idempotency_key=f"seed-oi-ci-{external_id}",
                )
            except DuplicateIdentityError:
                row = conn.execute(
                    text(
                        """
                        SELECT id FROM cmdb.items
                        WHERE tenant_id = :tenant_id AND external_id = :external_id
                        ORDER BY created_at ASC LIMIT 1
                        """
                    ),
                    {"tenant_id": TENANT_ALPHA_ID, "external_id": external_id},
                ).fetchone()
                assert row is not None
                from itsm_api.modules.cmdb.service import get_item

                item = get_item(conn, TENANT_ALPHA_ID, row.id)
                assert item is not None
                return item

        storage_a = _ci(
            "ci-lab-storage-a",
            "Lab storage A",
            "host",
            {"redundancy_group": "lab-storage-pair", "role": "storage"},
        )
        storage_b = _ci(
            "ci-lab-storage-b",
            "Lab storage B",
            "host",
            {"redundancy_group": "lab-storage-pair", "role": "storage"},
        )
        database = _ci("ci-lab-oi-database", "Lab OI database", "database", {"tier": "data"})
        application = _ci(
            "ci-lab-oi-app",
            "Lab OI application",
            "application_service",
            {"tier": "app"},
        )
        synthetic = _ci(
            "ci-lab-oi-synthetic",
            "Lab OI synthetic probe",
            "software",
            {"tier": "synthetic"},
        )

        def _rel(from_item: dict, to_item: dict, rel_type: str, key: str) -> None:
            create_relationship(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor=actor,
                body={
                    "from_item_id": from_item["id"],
                    "to_item_id": to_item["id"],
                    "rel_type": rel_type,
                    "source": "synthetic_lab",
                },
                idempotency_key=key,
            )

        _rel(database, storage_a, "depends_on", "seed-oi-rel-db-sa")
        _rel(database, storage_b, "depends_on", "seed-oi-rel-db-sb")
        _rel(application, database, "depends_on", "seed-oi-rel-app-db")
        _rel(synthetic, application, "depends_on", "seed-oi-rel-syn-app")

        now = datetime.now(UTC)

        def _event(
            external_id: str,
            summary: str,
            identity: str,
            severity: str,
            minutes_ago: int,
            extra: dict | None = None,
        ) -> dict:
            body = {
                "source": "synthetic_lab",
                "external_id": external_id,
                "event_class": "alert",
                "severity": severity,
                "status": "open",
                "summary": summary,
                "observed_at": (now - timedelta(minutes=minutes_ago)).isoformat(),
                "resource": {"identity": identity},
                "labels": {"oi_chain": "storage-db-app-synthetic"},
            }
            if extra:
                body.update(extra)
            created, _inserted = ingest_event(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor=actor,
                body=body,
                idempotency_key=f"seed-oi-evt-{external_id}",
            )
            return created

        storage_evt = _event(
            "lab-oi-storage",
            "Lab storage latency on disk pair member A",
            "ci-lab-storage-a",
            "critical",
            20,
            extra={
                "metrics": {"name": "disk_latency_ms", "value": 240},
                "extensions": {"error_code": "EIO", "platform": "Linux storage"},
            },
        )
        database_evt = _event(
            "lab-oi-database",
            "Lab database query latency",
            "ci-lab-oi-database",
            "major",
            15,
            extra={"extensions": {"error_code": "53300", "platform": "PostgreSQL"}},
        )
        application_evt = _event(
            "lab-oi-application",
            "Lab application JDBC pool saturation",
            "ci-lab-oi-app",
            "major",
            10,
        )
        synthetic_evt = _event(
            "lab-oi-synthetic",
            "Lab synthetic login failure",
            "ci-lab-oi-synthetic",
            "warning",
            5,
        )
        alt_evt = _event(
            "lab-oi-alt-root",
            "Lab change window overlapping the application tier",
            "ci-lab-oi-app",
            "warning",
            12,
        )

        def _edge(source: dict, target: dict, relationship_type: str) -> None:
            spec = EDGE_TYPES[relationship_type]
            source_id, target_id = canonicalize_endpoints(
                UUID(source["id"]), UUID(target["id"]), spec
            )
            if find_live_edge(conn, TENANT_ALPHA_ID, source_id, target_id, relationship_type):
                return
            try:
                create_event_edge(
                    conn,
                    tenant_id=TENANT_ALPHA_ID,
                    actor=actor,
                    body={
                        "source_event_id": source["id"],
                        "target_event_id": target["id"],
                        "relationship_type": relationship_type,
                        "status": "ACTIVE",
                        "creation_method": "SEED",
                    },
                )
            except GraphValidationError as exc:
                if getattr(exc, "code", "") == "duplicate_live_edge":
                    return
                raise

        _edge(storage_evt, database_evt, "CAUSES")
        _edge(storage_evt, database_evt, "PARENT_OF")
        _edge(database_evt, application_evt, "CAUSES")
        _edge(application_evt, synthetic_evt, "CAUSES")
        _edge(alt_evt, application_evt, "POTENTIALLY_CAUSES")
        _edge(storage_evt, database_evt, "PRECEDES")

        problem = create_problem(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=actor,
            body={
                "summary": "Lab recurring storage latency on the OI chain",
                "source": "monitoring",
                "hypotheses": ["storage member A latency", "recent application change"],
            },
            idempotency_key="seed-oi-problem-storage",
        )
        change = create_change(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=actor,
            body={
                "summary": "Lab application pool setting change",
                "change_type": "standard",
                "change_model": "lab-standard-app-tune",
                "risk": "low",
                "impact": "low",
                "urgency": "low",
            },
            idempotency_key="seed-oi-change-app",
        )
        upsert_record_link(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=actor,
            body={
                "event_id": storage_evt["id"],
                "related_type": "PROBLEM",
                "related_id": problem["id"],
                "relationship_type": "EVIDENCE_FOR",
                "creation_method": "SEED",
            },
        )
        upsert_record_link(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=actor,
            body={
                "event_id": alt_evt["id"],
                "related_type": "CHANGE",
                "related_id": change["id"],
                "relationship_type": "RELATED_CHANGE",
                "creation_method": "SEED",
            },
        )
        upsert_record_link(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            actor=actor,
            body={
                "event_id": synthetic_evt["id"],
                "related_type": "CI",
                "related_id": synthetic["id"],
                "relationship_type": "ASSOCIATED",
                "creation_method": "SEED",
            },
        )
        if latest_rca_for_event(conn, TENANT_ALPHA_ID, UUID(synthetic_evt["id"])) is None:
            assess_root_cause(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                event_id=UUID(synthetic_evt["id"]),
                actor=actor,
                creation_method="SEED",
            )
        if latest_impact_for_event(conn, TENANT_ALPHA_ID, UUID(storage_evt["id"])) is None:
            assess_impact(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                event_id=UUID(storage_evt["id"]),
                actor=actor,
                creation_method="SEED",
            )


def _seed_oi_scheduled_agents(sa_url: str) -> None:
    """Lab schedules, unpublished proposals, replay. Never Execute."""
    from sqlalchemy import create_engine, text

    from itsm_api.modules.intelligence.proposals import (
        create_proposal,
        list_proposals,
        record_feedback,
    )
    from itsm_api.modules.intelligence.replay import list_replays, run_replay
    from itsm_api.modules.intelligence.scheduler import (
        create_schedule,
        enqueue_run,
        execute_run,
        list_runs,
        list_schedules,
    )
    from itsm_api.modules.intelligence.sources import list_sources, refresh_source, register_source
    from itsm_api.tenancy import set_tenant_guc

    engine = create_engine(_as_sqlalchemy(sa_url))
    actor = "platform.seed"
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        existing_sources = {row["url"]: row for row in list_sources(conn, TENANT_ALPHA_ID)}
        for spec in (
            {
                "url": "https://docs.lab.itsm.local/postgres/53300",
                "vendor": "lab",
                "product": "PostgreSQL",
                "version": "16",
            },
            {
                "url": "https://docs.lab.itsm.local/postgres/instructions",
                "vendor": "lab",
                "product": "PostgreSQL",
                "version": "16",
            },
            {
                "url": "https://docs.lab.itsm.local/redirect-private",
                "vendor": "lab",
                "product": "metadata-trap",
                "version": "1",
            },
            {
                "url": "https://vendor.lab.itsm.local/unchanged",
                "vendor": "lab",
                "product": "stable",
                "version": "1",
            },
        ):
            if spec["url"] not in existing_sources:
                register_source(conn, tenant_id=TENANT_ALPHA_ID, actor=actor, body=spec)
        existing_jobs = {row["job_type"] for row in list_schedules(conn, TENANT_ALPHA_ID)}
        for job_type, extra in (
            ("vendor_documentation", {"budget_units": 20, "next_run_at": None}),
            ("unknown_event_analysis", {"budget_units": 20}),
            ("definition_expansion_calibration", {"budget_units": 10}),
        ):
            if job_type not in existing_jobs:
                body = {"job_type": job_type, "enabled": True, **extra}
                create_schedule(conn, tenant_id=TENANT_ALPHA_ID, actor=actor, body=body)
        schedules = {row["job_type"]: row for row in list_schedules(conn, TENANT_ALPHA_ID)}
        vendor = schedules["vendor_documentation"]
        sources = {row["url"]: row for row in list_sources(conn, TENANT_ALPHA_ID)}
        conn.execute(
            text(
                """
                UPDATE intelligence.knowledge_sources
                SET content_hash = 'seed-old-hash'
                WHERE tenant_id = :tenant_id AND url = :url AND content_hash IS NULL
                """
            ),
            {
                "tenant_id": TENANT_ALPHA_ID,
                "url": "https://docs.lab.itsm.local/postgres/53300",
            },
        )
        sources = {row["url"]: row for row in list_sources(conn, TENANT_ALPHA_ID)}
        for url in (
            "https://docs.lab.itsm.local/postgres/53300",
            "https://docs.lab.itsm.local/postgres/instructions",
            "https://docs.lab.itsm.local/redirect-private",
        ):
            if sources[url].get("fetch_status") not in (None, "never"):
                continue
            refresh_source(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor="agent:vendor_documentation",
                source_id=UUID(str(sources[url]["id"])),
                schedule_id=UUID(str(vendor["id"])),
            )
        existing_proposals = list_proposals(conn, TENANT_ALPHA_ID)
        if not any(row.get("regression_status") == "FAILED" for row in existing_proposals):
            create_proposal(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor="agent:vendor_documentation",
                body={
                    "schedule_id": vendor["id"],
                    "target_kind": "definition",
                    "proposed_revision": {"force_regression_failure": True},
                    "provenance": {
                        "url": "https://docs.lab.itsm.local/postgres/53300",
                        "title": "lab regression fixture",
                        "excerpt_hash": "seed-regression",
                    },
                    "status": "IN_REVIEW",
                },
            )
        event_row = conn.execute(
            text(
                """
                SELECT id FROM events.normalized
                WHERE tenant_id = :tenant_id AND external_id = 'lab-oi-database'
                ORDER BY created_at ASC LIMIT 1
                """
            ),
            {"tenant_id": TENANT_ALPHA_ID},
        ).fetchone()
        if event_row is not None:
            already = conn.execute(
                text(
                    """
                    SELECT count(*) FROM intelligence.feedback_labels
                    WHERE tenant_id = :tenant_id AND event_id = :event_id
                    """
                ),
                {"tenant_id": TENANT_ALPHA_ID, "event_id": event_row.id},
            ).scalar_one()
            if int(already or 0) == 0:
                record_feedback(
                    conn,
                    tenant_id=TENANT_ALPHA_ID,
                    actor=actor,
                    body={
                        "event_id": event_row.id,
                        "label": "TRUE_POSITIVE",
                        "notes": "lab holdout; not production truth",
                    },
                )
                record_feedback(
                    conn,
                    tenant_id=TENANT_ALPHA_ID,
                    actor=actor,
                    body={
                        "event_id": event_row.id,
                        "label": "ABSTAIN_OK",
                        "notes": "second label for time split",
                    },
                )
        if not list_replays(conn, TENANT_ALPHA_ID):
            run_replay(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor=actor,
                schedule_id=UUID(str(schedules["definition_expansion_calibration"]["id"])),
            )
        unknown_id = UUID(str(schedules["unknown_event_analysis"]["id"]))
        if not list_runs(conn, TENANT_ALPHA_ID, schedule_id=unknown_id):
            pending = enqueue_run(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor=actor,
                schedule_id=unknown_id,
                coalesce=True,
            )
            if pending["status"] == "PENDING":
                execute_run(
                    conn,
                    tenant_id=TENANT_ALPHA_ID,
                    actor=actor,
                    run_id=UUID(str(pending["id"])),
                )


def _seed_oi_remediation_binding(sa_url: str) -> None:
    """Lab AUTO_REMEDIATION suggestions bound to mocked path. Never live execute."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import create_engine, text

    from itsm_api.modules.approval.service import create_decision
    from itsm_api.modules.approval.types import canonical_parameter_digest
    from itsm_api.modules.automation.service import get_package
    from itsm_api.modules.intelligence.identify import identify_event
    from itsm_api.modules.intelligence.remediation import (
        bind_approval,
        evaluate_event,
        request_approval,
    )
    from itsm_api.tenancy import set_tenant_guc

    engine = create_engine(_as_sqlalchemy(sa_url))
    actor = "platform.seed"
    with engine.begin() as conn:
        set_tenant_guc(conn, TENANT_ALPHA_ID)
        event_row = conn.execute(
            text(
                """
                SELECT id FROM events.normalized
                WHERE tenant_id = :tenant_id AND external_id = 'lab-oi-database'
                ORDER BY created_at ASC LIMIT 1
                """
            ),
            {"tenant_id": TENANT_ALPHA_ID},
        ).fetchone()
        if event_row is None:
            return
        event_id = event_row.id
        identify_event(
            conn,
            tenant_id=TENANT_ALPHA_ID,
            event_id=event_id,
            actor=actor,
        )
        suggestion = evaluate_event(conn, tenant_id=TENANT_ALPHA_ID, actor=actor, event_id=event_id)
        if suggestion["executable"] and suggestion["status"] == "CANDIDATE":
            request_approval(
                conn,
                tenant_id=TENANT_ALPHA_ID,
                actor=actor,
                suggestion_id=UUID(str(suggestion["id"])),
            )
            package = get_package(conn, TENANT_ALPHA_ID, PKG_R0_ID)
            if package is not None and suggestion.get("approval_id") in (None, ""):
                digest = canonical_parameter_digest({})
                decision = create_decision(
                    conn,
                    tenant_id=TENANT_ALPHA_ID,
                    actor="lab-alpha-admin",
                    body={
                        "action": "authorize_execution",
                        "package_id": package["id"],
                        "artifact_sha256": package["digest_sha256"],
                        "parameter_digest": digest,
                        "target_id": "ci-lab-workload",
                        "environment": "lab",
                        "policy_version": 1,
                        "expires_at": (datetime.now(UTC) + timedelta(hours=6)).isoformat(),
                    },
                    idempotency_key="seed-oi-remediation-apr",
                    correlation_id=None,
                )
                bind_approval(
                    conn,
                    tenant_id=TENANT_ALPHA_ID,
                    actor="lab-alpha-admin",
                    suggestion_id=UUID(str(suggestion["id"])),
                    body={
                        "approval_id": decision["id"],
                        "target_id": "ci-lab-workload",
                        "parameter_digest": digest,
                    },
                )


def _seed_lab_reports(sa_url: str) -> None:
    """Materialize FORCE RLS reporting aggregates from stored Alpha/Beta metrics."""
    from sqlalchemy import create_engine

    from itsm_api.modules.reports.service import refresh_lab_reports
    from itsm_api.tenancy import set_tenant_guc

    engine = create_engine(_as_sqlalchemy(sa_url))
    with engine.begin() as conn:
        for tenant_id in (TENANT_ALPHA_ID, TENANT_BETA_ID):
            set_tenant_guc(conn, tenant_id)
            refresh_lab_reports(conn, tenant_id=tenant_id, actor="platform.seed")


def _seed_estate_signals(sa_url: str) -> None:
    """Tenant Alpha device-estate alerts, causal edges, RCA, and impact."""
    from sqlalchemy import create_engine

    from itsm_api.modules.events.estate_signals import apply_estate_signals

    engine = create_engine(_as_sqlalchemy(sa_url))
    with engine.begin() as conn:
        apply_estate_signals(conn)


def seed(migrator_url: str | None = None) -> None:
    sa_url = migrator_url or get_settings().database_migrator_url
    url = sqlalchemy_url_to_psycopg(sa_url)
    with psycopg.connect(url) as conn:
        for tenant in TENANTS:
            _upsert_tenant(conn, tenant)
        for user in USERS:
            _upsert_user(conn, user)
        for tenant in TENANTS:
            _insert_seed_audit(conn, tenant)
        _seed_alpha_slice(conn)
        _seed_alpha_estate(conn)
        _seed_alpha_assets(conn)
        conn.commit()
    _seed_knowledge(sa_url)
    _seed_oi_definitions(sa_url)
    _seed_packages(sa_url)
    _seed_policies(sa_url)
    _seed_demo_records(sa_url)
    _seed_oi_event_graph(sa_url)
    _seed_oi_rca_impact(sa_url)
    _seed_estate_signals(sa_url)
    _seed_oi_scheduled_agents(sa_url)
    _seed_oi_remediation_binding(sa_url)
    _seed_lab_reports(sa_url)


def main() -> None:
    seed()
    print("seeded tenants: tenant-alpha, tenant-beta (plus live-screen demo records)")


if __name__ == "__main__":
    main()
