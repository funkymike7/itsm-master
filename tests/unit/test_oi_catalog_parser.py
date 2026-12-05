"""OI catalogs parse as unpublished hypotheses. Not knowledge articles."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from itsm_api.errors import load_openapi
from itsm_api.modules.intelligence.catalogs import parse_catalog, parse_catalogs
from itsm_api.modules.intelligence.types import (
    AUTO_REMEDIATION_VALUES,
    CATALOG_FAMILIES,
    EXPECTED_AUTO_REMEDIATION,
    EXPECTED_FILE_COUNTS,
    EXPECTED_TOTAL,
    packaged_catalog_dir,
)

ROOT = Path(__file__).resolve().parents[2]
IMPORTER = ROOT / "apps/api/src/itsm_api/modules/intelligence/import_catalog.py"
ADR = ROOT / "docs/adr/0047-oi-catalog-import.md"


@pytest.mark.unit
def test_sixteen_catalogs_skip_header_and_match_spec_counts() -> None:
    rows, quarantined = parse_catalogs()
    assert quarantined == []
    assert len(rows) == EXPECTED_TOTAL
    by_file = Counter(row.source_file for row in rows)
    assert by_file == EXPECTED_FILE_COUNTS
    assert set(CATALOG_FAMILIES) == set(EXPECTED_FILE_COUNTS)
    auto = Counter(row.auto_remediation for row in rows)
    assert auto == EXPECTED_AUTO_REMEDIATION
    assert set(auto) <= set(AUTO_REMEDIATION_VALUES)


@pytest.mark.unit
def test_header_row_inside_records_is_skipped() -> None:
    path = packaged_catalog_dir() / "linux_list.txt"
    rows, quarantined = parse_catalog(path)
    assert quarantined == []
    assert len(rows) == EXPECTED_FILE_COUNTS["linux_list.txt"]
    assert all(row.product_label != "PLATFORM" for row in rows)
    assert all(row.family == "linux" for row in rows)
    assert all(row.family_prefix == "LNX" for row in rows)


@pytest.mark.unit
def test_platform_is_product_label_not_knowledge_enum() -> None:
    rows, quarantined = parse_catalogs()
    assert quarantined == []
    knowledge_enum = {
        "windows",
        "linux",
        "kubernetes",
        "network",
        "database",
        "iseries",
        "middleware",
    }
    labels = {row.product_label for row in rows}
    assert "Linux errno" in labels
    assert "Apache Kafka / Confluent" in labels or any("Kafka" in label for label in labels)
    assert not labels <= knowledge_enum
    ibm_i = [row for row in rows if row.product_label == "IBM i"]
    assert ibm_i
    assert all(row.family == "unix" for row in ibm_i)
    patrol = [row for row in rows if row.product_label.startswith("BMC PATROL")]
    assert patrol
    assert all(row.family == "monitoring" for row in patrol)


@pytest.mark.unit
def test_malformed_rows_quarantine_without_accepting(tmp_path: Path) -> None:
    src = packaged_catalog_dir() / "backup_list.txt"
    dest = tmp_path / "backup_list.txt"
    extra = "\n".join(
        [
            "TOO|FEW|FIELDS",
            "Linux errno|999|bad|FILE|WARNING|cause|action|EXPLODE",
            "Linux errno|998|bad|FILE|UNKNOWN|cause|action|NO",
            "PLATFORM|ERROR_CODE|MESSAGE_PATTERN|CATEGORY|"
            "DEFAULT_SEVERITY|PROBABLE_CAUSE|RECOMMENDED_ACTION|AUTO_REMEDIATION",
        ]
    )
    dest.write_text(
        src.read_text(encoding="utf-8").replace("END_RECORDS", extra + "\nEND_RECORDS"),
        encoding="utf-8",
    )
    rows, quarantined = parse_catalog(dest)
    assert len(rows) == EXPECTED_FILE_COUNTS["backup_list.txt"]
    reasons = {item.reason for item in quarantined}
    assert reasons == {"field_count", "invalid_auto_remediation", "invalid_severity"}
    assert all(item.source_file == "backup_list.txt" for item in quarantined)


@pytest.mark.unit
def test_importer_never_calls_execute_and_stays_off_knowledge() -> None:
    source = IMPORTER.read_text(encoding="utf-8")
    assert "modules.execution" not in source
    assert "knowledge.articles" not in source
    assert "knowledge_corpus" not in source
    assert "create_article" not in source
    assert "Never Execute" in source
    adr = ADR.read_text(encoding="utf-8")
    assert "0.9.0-phase9" in adr
    assert "unpublished" in adr.lower()
    assert "/knowledge" in adr
    assert "Execute" in adr
    assert "not certified" in adr.lower() or "uncertified" in adr.lower()
    openapi = load_openapi()
    assert openapi["info"]["version"] == "0.9.0-phase9"
    paths = openapi["paths"]
    assert not any("/intelligence" in path for path in paths)
    assert "/knowledge/articles" in paths
    seed = (ROOT / "apps/api/src/itsm_api/devseed.py").read_text(encoding="utf-8")
    assert "_seed_oi_definitions(sa_url)" in seed
    assert "create_article" in seed
    assert "import_catalogs" in seed
