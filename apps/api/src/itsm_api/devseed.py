"""Idempotent lab seed: two synthetic tenants. Run as itsm_migrator (BYPASSRLS)."""

from __future__ import annotations

from uuid import NAMESPACE_URL, UUID, uuid5

import psycopg

from itsm_api.config import get_settings
from itsm_api.db import sqlalchemy_url_to_psycopg
from itsm_api.lab import PLATFORM_ACTOR_ID, TENANTS, USERS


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


def seed(migrator_url: str | None = None) -> None:
    url = sqlalchemy_url_to_psycopg(migrator_url or get_settings().database_migrator_url)
    with psycopg.connect(url) as conn:
        for tenant in TENANTS:
            _upsert_tenant(conn, tenant)
        for user in USERS:
            _upsert_user(conn, user)
        for tenant in TENANTS:
            _insert_seed_audit(conn, tenant)
        conn.commit()


def main() -> None:
    seed()
    print("seeded tenants: tenant-alpha, tenant-beta")


if __name__ == "__main__":
    main()
