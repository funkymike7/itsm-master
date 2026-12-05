"""Tenant Alpha lab device estate. Synthetic. Not a live cloud inventory."""

from __future__ import annotations

from pathlib import Path

import pytest

from itsm_api.modules.cmdb.estate import (
    DEVICE_CLASSES as ESTATE_DEVICE_CLASSES,
)
from itsm_api.modules.cmdb.estate import (
    ESTATE_ITEMS,
    ESTATE_RELATIONSHIPS,
    hierarchical_cycle,
    missing_endpoints,
)
from itsm_api.modules.cmdb.types import CI_CLASSES, DEVICE_CLASSES, RELATIONSHIP_TYPES
from itsm_api.modules.intelligence.rca import LAYER_SCORE

ROOT = Path(__file__).resolve().parents[2]
WEB_CMDB = ROOT / "apps/web/lib/cmdb.ts"
MIGRATION = ROOT / "migrations/versions/0040_cmdb_device_classes.py"
OPENAPI = ROOT / "packages/api-contracts/openapi.yaml"

PLATFORMS = ("linux", "windows", "aws", "azure")


@pytest.mark.unit
def test_each_platform_has_a_vm_and_a_container() -> None:
    classes = {item.ci_class for item in ESTATE_ITEMS}
    for platform in PLATFORMS:
        assert f"{platform}_virtual_machine" in classes
        assert f"{platform}_container" in classes
        assert any(item.ci_class == f"{platform}_virtual_machine" for item in ESTATE_ITEMS)
        assert any(item.ci_class == f"{platform}_container" for item in ESTATE_ITEMS)


@pytest.mark.unit
def test_estate_matches_allowed_classes_and_has_no_cycle() -> None:
    assert ESTATE_DEVICE_CLASSES == DEVICE_CLASSES
    assert set(DEVICE_CLASSES) <= set(CI_CLASSES)
    assert missing_endpoints() == []
    assert hierarchical_cycle() is None
    assert len({item.display_id for item in ESTATE_ITEMS}) == len(ESTATE_ITEMS)
    assert len({item.external_id for item in ESTATE_ITEMS}) == len(ESTATE_ITEMS)
    assert len({rel.display_id for rel in ESTATE_RELATIONSHIPS}) == len(ESTATE_RELATIONSHIPS)
    edge = {(rel.from_key, rel.to_key, rel.rel_type) for rel in ESTATE_RELATIONSHIPS}
    assert len(edge) == len(ESTATE_RELATIONSHIPS)
    for item in ESTATE_ITEMS:
        assert item.ci_class in CI_CLASSES
        assert item.external_id.startswith("lab:")
    for rel in ESTATE_RELATIONSHIPS:
        assert rel.rel_type in RELATIONSHIP_TYPES
    used = {rel.rel_type for rel in ESTATE_RELATIONSHIPS}
    assert set(RELATIONSHIP_TYPES) <= used


@pytest.mark.unit
def test_device_classes_are_in_the_check_and_the_form() -> None:
    migration = MIGRATION.read_text(encoding="utf-8")
    web = WEB_CMDB.read_text(encoding="utf-8")
    for name in DEVICE_CLASSES:
        assert f'"{name}"' in migration
        assert name in web
        assert name in CI_CLASSES
    assert "Linux virtual machine" in web
    assert "Azure container" in web
    assert "Lab device types" in web
    openapi = OPENAPI.read_text(encoding="utf-8")
    assert 'version: "0.9.0-phase9"' in openapi or "version: 0.9.0-phase9" in openapi


@pytest.mark.unit
def test_device_classes_rank_with_hosts_and_workloads() -> None:
    for name in DEVICE_CLASSES:
        if name.endswith("_virtual_machine"):
            assert LAYER_SCORE[name] == LAYER_SCORE["host"]
        else:
            assert LAYER_SCORE[name] == LAYER_SCORE["workload"]
