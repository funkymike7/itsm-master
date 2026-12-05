"""Additive UCEM fields on events.normalized. No unique-key change.

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-05
"""

from __future__ import annotations

from alembic import op

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE events.normalized
            ADD COLUMN condition_fingerprint TEXT,
            ADD COLUMN episode_id UUID,
            ADD COLUMN extensions JSONB NOT NULL DEFAULT '{}'::jsonb
        """
    )
    op.execute(
        """
        CREATE INDEX events_n_condition_fp_idx
        ON events.normalized (tenant_id, source, condition_fingerprint)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS events_n_condition_fp_idx")
    op.execute(
        """
        ALTER TABLE events.normalized
            DROP COLUMN IF EXISTS extensions,
            DROP COLUMN IF EXISTS episode_id,
            DROP COLUMN IF EXISTS condition_fingerprint
        """
    )
