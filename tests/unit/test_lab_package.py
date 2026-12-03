"""ITSM-PKG-001: Compose lab package, no registry push."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
LAB_PACKAGE_VERSION = "0.9.0-phase9"


@pytest.mark.unit
def test_lab_package_version_matches_openapi() -> None:
    openapi = yaml.safe_load(
        (ROOT / "packages/api-contracts/openapi.yaml").read_text(encoding="utf-8")
    )
    assert openapi["info"]["version"] == LAB_PACKAGE_VERSION
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert LAB_PACKAGE_VERSION in readme
    assert LAB_PACKAGE_VERSION in notice
    assert LAB_PACKAGE_VERSION in changelog
    assert "not a commercial sku" in readme.lower() or "not a commercial sku" in notice.lower()
    assert "Unreleased" in changelog
    assert "Phases 1–8" in changelog or "Phases 1-8" in changelog
    assert "OPS-001" in changelog
    assert "ITIL" in changelog


@pytest.mark.unit
def test_compose_api_and_web_build_from_dockerfiles() -> None:
    assert (ROOT / "apps/api/Dockerfile").is_file()
    assert (ROOT / "apps/web/Dockerfile").is_file()
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    api = compose["services"]["api"]["build"]
    web = compose["services"]["web"]["build"]
    assert api["dockerfile"] == "apps/api/Dockerfile"
    assert web["dockerfile"] == "apps/web/Dockerfile"
    assert api.get("context", ".") in {".", None} or api["context"] == "."
    assert "grafana" not in compose["services"]
    assert "valkey" not in compose["services"]


@pytest.mark.unit
def test_ci_builds_images_without_login_or_push() -> None:
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "docker compose build api web" in ci
    lowered = ci.lower()
    assert "docker login" not in lowered
    assert "docker push" not in lowered
    assert "docker save" not in lowered
    assert "--push" not in lowered
    taskfile = (ROOT / "Taskfile.yml").read_text(encoding="utf-8")
    assert "docker compose build api web" in taskfile
    assert "docker push" not in taskfile.lower()
    assert not (ROOT / "infrastructure/helm").exists()
    assert not (ROOT / "infrastructure/kubernetes").exists()
    assert not (ROOT / "infrastructure/terraform").exists()
