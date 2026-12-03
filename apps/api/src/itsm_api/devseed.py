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
            %(id)s, %(tenant_id)s, %(display_id)s, %(name)s, %(ci_class)s, 'manual',
            %(external_id)s, 'lab', 'platform', 'in_service', NULL, now(), 1,
            'ok', '{}'::jsonb, now(), %(actor)s, now(), %(actor)s, 1
        )
        ON CONFLICT (id) DO NOTHING
        """,
        {
            "id": item_id,
            "tenant_id": TENANT_ALPHA_ID,
            "display_id": display_id,
            "name": name,
            "ci_class": ci_class,
            "external_id": external_id,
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
) -> None:
    conn.execute(
        """
        INSERT INTO cmdb.relationships (
            id, tenant_id, display_id, from_item_id, to_item_id, rel_type, source,
            ended_at, created_at, created_by, updated_at, updated_by, record_version
        )
        VALUES (
            %(id)s, %(tenant_id)s, %(display_id)s, %(from_id)s, %(to_id)s, %(rel_type)s,
            'manual', NULL, now(), %(actor)s, now(), %(actor)s, 1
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
        _seed_alpha_assets(conn)
        conn.commit()
    _seed_knowledge(sa_url)
    _seed_packages(sa_url)
    _seed_policies(sa_url)


def main() -> None:
    seed()
    print("seeded tenants: tenant-alpha, tenant-beta")


if __name__ == "__main__":
    main()
