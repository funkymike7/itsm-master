"""Import OI catalogs as unpublished draft definitions. Never Execute."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from sqlalchemy import text
from sqlalchemy.engine import Connection

from itsm_api.lab import PLATFORM_ACTOR_ID
from itsm_api.modules.intelligence.catalogs import file_hash, parse_catalog
from itsm_api.modules.intelligence.types import (
    CATALOG_FAMILIES,
    LIFECYCLE_DRAFT,
    CatalogRow,
    ImportReport,
    QuarantineRow,
    catalog_files,
    packaged_catalog_dir,
    raw_fields_payload,
)
from itsm_api.tenancy import set_tenant_guc

DEFINITION_NS = uuid5(NAMESPACE_URL, "itsm:oi-definition")


def _actor_id(connection: Connection, subject: str) -> UUID:
    row = connection.execute(
        text("SELECT id FROM identity.users WHERE subject = :sub"),
        {"sub": subject},
    ).fetchone()
    if row is None:
        return PLATFORM_ACTOR_ID
    return row.id


def definition_id(tenant_id: UUID, source_file: str, digest: str) -> UUID:
    return uuid5(DEFINITION_NS, f"{tenant_id}:{source_file}:{digest}")


def revision_id(def_id: UUID) -> UUID:
    return uuid5(DEFINITION_NS, f"rev:{def_id}:1")


def _display_id(prefix: str, index: int) -> str:
    return f"OI-{prefix}-{index:04d}"


def _max_display_index(connection: Connection, tenant_id: UUID, prefix: str) -> int:
    row = connection.execute(
        text(
            """
            SELECT COALESCE(MAX(CAST(split_part(display_id, '-', 3) AS int)), 0)
            FROM intelligence.definitions
            WHERE tenant_id = :tenant_id
              AND display_id LIKE :pattern
            """
        ),
        {"tenant_id": tenant_id, "pattern": f"OI-{prefix}-%"},
    ).fetchone()
    return int(row[0]) if row is not None else 0


def _insert_batch(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor_id: UUID,
    source_file: str,
    digest: str,
    accepted: int,
    quarantined: int,
    now: datetime,
) -> UUID:
    batch_id = uuid4()
    connection.execute(
        text(
            """
            INSERT INTO intelligence.import_batches (
                id, tenant_id, source_file, file_hash, accepted, quarantined,
                dry_run, created_at, created_by
            ) VALUES (
                :id, :tenant_id, :source_file, :file_hash, :accepted, :quarantined,
                false, :created_at, :created_by
            )
            """
        ),
        {
            "id": batch_id,
            "tenant_id": tenant_id,
            "source_file": source_file,
            "file_hash": digest,
            "accepted": accepted,
            "quarantined": quarantined,
            "created_at": now,
            "created_by": actor_id,
        },
    )
    return batch_id


def _insert_quarantine(
    connection: Connection,
    *,
    tenant_id: UUID,
    batch_id: UUID,
    row: QuarantineRow,
    now: datetime,
) -> None:
    connection.execute(
        text(
            """
            INSERT INTO intelligence.import_quarantine (
                id, tenant_id, batch_id, source_file, line_number, reason,
                raw_line, created_at
            ) VALUES (
                :id, :tenant_id, :batch_id, :source_file, :line_number, :reason,
                :raw_line, :created_at
            )
            """
        ),
        {
            "id": uuid4(),
            "tenant_id": tenant_id,
            "batch_id": batch_id,
            "source_file": row.source_file,
            "line_number": row.line_number,
            "reason": row.reason,
            "raw_line": row.raw_line,
            "created_at": now,
        },
    )


def _insert_definition(
    connection: Connection,
    *,
    tenant_id: UUID,
    actor_id: UUID,
    row: CatalogRow,
    display_id: str,
    now: datetime,
) -> bool:
    def_id = definition_id(tenant_id, row.source_file, row.row_hash)
    rev_id = revision_id(def_id)
    inserted = connection.execute(
        text(
            """
            INSERT INTO intelligence.definitions (
                id, tenant_id, display_id, source_file, row_hash, family,
                product_label, lifecycle, current_revision_id,
                created_at, created_by, updated_at, updated_by
            ) VALUES (
                :id, :tenant_id, :display_id, :source_file, :row_hash, :family,
                :product_label, :lifecycle, :current_revision_id,
                :created_at, :created_by, :updated_at, :updated_by
            )
            ON CONFLICT (tenant_id, source_file, row_hash) DO NOTHING
            RETURNING id
            """
        ),
        {
            "id": def_id,
            "tenant_id": tenant_id,
            "display_id": display_id,
            "source_file": row.source_file,
            "row_hash": row.row_hash,
            "family": row.family,
            "product_label": row.product_label,
            "lifecycle": LIFECYCLE_DRAFT,
            "current_revision_id": rev_id,
            "created_at": now,
            "created_by": actor_id,
            "updated_at": now,
            "updated_by": actor_id,
        },
    ).fetchone()
    if inserted is None:
        return False
    connection.execute(
        text(
            """
            INSERT INTO intelligence.definition_revisions (
                id, tenant_id, definition_id, revision, error_code,
                message_pattern, category, suggested_severity, probable_cause,
                recommended_action, auto_remediation, raw_fields,
                created_at, created_by
            ) VALUES (
                :id, :tenant_id, :definition_id, 1, :error_code,
                :message_pattern, :category, :suggested_severity, :probable_cause,
                :recommended_action, :auto_remediation, CAST(:raw_fields AS jsonb),
                :created_at, :created_by
            )
            """
        ),
        {
            "id": rev_id,
            "tenant_id": tenant_id,
            "definition_id": def_id,
            "error_code": row.error_code,
            "message_pattern": row.message_pattern,
            "category": row.category,
            "suggested_severity": row.suggested_severity,
            "probable_cause": row.probable_cause,
            "recommended_action": row.recommended_action,
            "auto_remediation": row.auto_remediation,
            "raw_fields": json.dumps(raw_fields_payload(row)),
            "created_at": now,
            "created_by": actor_id,
        },
    )
    return True


def import_catalogs(
    connection: Connection,
    tenant_id: UUID,
    actor: str,
    *,
    catalog_dir: Path | None = None,
) -> ImportReport:
    """Load packaged catalogs as draft definitions. Does not call Execute."""
    set_tenant_guc(connection, tenant_id)
    actor_id = _actor_id(connection, actor)
    now = datetime.now(UTC)
    root = catalog_dir or packaged_catalog_dir()
    accepted_total = 0
    inserted_total = 0
    skipped_total = 0
    quarantined_total = 0
    batches = 0
    next_index: dict[str, int] = {}

    for path in catalog_files(root):
        if path.name not in CATALOG_FAMILIES:
            continue
        rows, rejected = parse_catalog(path)
        accepted_total += len(rows)
        quarantined_total += len(rejected)
        batch_id = _insert_batch(
            connection,
            tenant_id=tenant_id,
            actor_id=actor_id,
            source_file=path.name,
            digest=file_hash(path) if path.exists() else "",
            accepted=len(rows),
            quarantined=len(rejected),
            now=now,
        )
        batches += 1
        for item in rejected:
            _insert_quarantine(
                connection,
                tenant_id=tenant_id,
                batch_id=batch_id,
                row=item,
                now=now,
            )
        for row in rows:
            prefix = row.family_prefix
            if prefix not in next_index:
                next_index[prefix] = _max_display_index(connection, tenant_id, prefix)
            display_id = _display_id(prefix, next_index[prefix] + 1)
            if _insert_definition(
                connection,
                tenant_id=tenant_id,
                actor_id=actor_id,
                row=row,
                display_id=display_id,
                now=now,
            ):
                next_index[prefix] += 1
                inserted_total += 1
            else:
                skipped_total += 1

    return ImportReport(
        accepted=accepted_total,
        inserted=inserted_total,
        skipped_existing=skipped_total,
        quarantined=quarantined_total,
        batches=batches,
    )
