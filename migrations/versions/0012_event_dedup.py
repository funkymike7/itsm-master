"""Unique (tenant_id, source, fingerprint) plus occurrence_count/last_seen.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE events.normalized
            ADD COLUMN occurrence_count INT NOT NULL DEFAULT 1,
            ADD COLUMN last_seen TIMESTAMPTZ
        """
    )
    op.execute(
        "UPDATE events.normalized SET last_seen = received_at WHERE last_seen IS NULL"
    )
    op.execute("ALTER TABLE events.normalized ALTER COLUMN last_seen SET NOT NULL")
    op.execute(
        """
        DELETE FROM events.normalized n
        WHERE n.id NOT IN (
            SELECT DISTINCT ON (tenant_id, source, fingerprint) id
            FROM events.normalized
            ORDER BY tenant_id, source, fingerprint, created_at ASC, id ASC
        )
        """
    )
    op.execute("DROP INDEX IF EXISTS events_n_fingerprint_idx")
    op.execute(
        """
        CREATE UNIQUE INDEX events_n_fingerprint_uidx
        ON events.normalized (tenant_id, source, fingerprint)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS events_n_fingerprint_uidx")
    op.execute(
        """
        CREATE INDEX events_n_fingerprint_idx
        ON events.normalized (tenant_id, source, fingerprint)
        """
    )
    op.execute("ALTER TABLE events.normalized DROP COLUMN IF EXISTS last_seen")
    op.execute("ALTER TABLE events.normalized DROP COLUMN IF EXISTS occurrence_count")
