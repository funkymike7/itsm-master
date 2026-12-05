"""Parse pipe-delimited OI catalogs. Skip the in-band header. Never Execute."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from pathlib import Path

from itsm_api.modules.intelligence.types import (
    AUTO_REMEDIATION_VALUES,
    CATALOG_FAMILIES,
    CATALOG_SEVERITIES,
    HEADER_COLUMNS,
    CatalogRow,
    QuarantineRow,
    catalog_files,
    packaged_catalog_dir,
    severity_to_stored,
)

BEGIN_RECORDS = "BEGIN_RECORDS"
END_RECORDS = "END_RECORDS"


def row_hash(fields: Iterable[str]) -> str:
    payload = "\x1f".join(part.strip() for part in fields)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _is_header(fields: list[str]) -> bool:
    if len(fields) != len(HEADER_COLUMNS):
        return False
    return tuple(part.strip().upper() for part in fields) == HEADER_COLUMNS


def parse_catalog(path: Path) -> tuple[list[CatalogRow], list[QuarantineRow]]:
    family_entry = CATALOG_FAMILIES.get(path.name)
    accepted: list[CatalogRow] = []
    quarantined: list[QuarantineRow] = []
    if family_entry is None:
        quarantined.append(
            QuarantineRow(
                source_file=path.name,
                line_number=0,
                reason="unknown_catalog_family",
                raw_line="",
            )
        )
        return accepted, quarantined

    family, prefix = family_entry
    in_records = False
    text = path.read_text(encoding="utf-8")
    for line_number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not in_records:
            if line == BEGIN_RECORDS:
                in_records = True
            continue
        if line == END_RECORDS:
            break
        if not line:
            continue
        fields = [part.strip() for part in line.split("|")]
        if _is_header(fields):
            continue
        if len(fields) != len(HEADER_COLUMNS):
            quarantined.append(
                QuarantineRow(
                    source_file=path.name,
                    line_number=line_number,
                    reason="field_count",
                    raw_line=line,
                )
            )
            continue
        (
            product_label,
            error_code,
            message_pattern,
            category,
            default_severity,
            probable_cause,
            recommended_action,
            auto_remediation,
        ) = fields
        if not product_label or not error_code or not message_pattern:
            quarantined.append(
                QuarantineRow(
                    source_file=path.name,
                    line_number=line_number,
                    reason="missing_identity_field",
                    raw_line=line,
                )
            )
            continue
        if default_severity not in CATALOG_SEVERITIES:
            quarantined.append(
                QuarantineRow(
                    source_file=path.name,
                    line_number=line_number,
                    reason="invalid_severity",
                    raw_line=line,
                )
            )
            continue
        if auto_remediation not in AUTO_REMEDIATION_VALUES:
            quarantined.append(
                QuarantineRow(
                    source_file=path.name,
                    line_number=line_number,
                    reason="invalid_auto_remediation",
                    raw_line=line,
                )
            )
            continue
        accepted.append(
            CatalogRow(
                source_file=path.name,
                line_number=line_number,
                family=family,
                family_prefix=prefix,
                product_label=product_label,
                error_code=error_code,
                message_pattern=message_pattern,
                category=category,
                suggested_severity=severity_to_stored(default_severity),
                probable_cause=probable_cause,
                recommended_action=recommended_action,
                auto_remediation=auto_remediation,
                raw_fields=tuple(fields),
                row_hash=row_hash(fields),
            )
        )
    return accepted, quarantined


def parse_catalogs(
    catalog_dir: Path | None = None,
) -> tuple[list[CatalogRow], list[QuarantineRow]]:
    accepted: list[CatalogRow] = []
    quarantined: list[QuarantineRow] = []
    root = catalog_dir or packaged_catalog_dir()
    for path in catalog_files(root):
        rows, rejected = parse_catalog(path)
        accepted.extend(rows)
        quarantined.extend(rejected)
    return accepted, quarantined
