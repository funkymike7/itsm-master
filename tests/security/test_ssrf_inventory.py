"""Name SSRF and upload surfaces. Do not add an upload API."""

from __future__ import annotations

from pathlib import Path

import pytest

from itsm_api.errors import load_openapi
from itsm_api.modules.forms.types import FormValidationError, assert_subset_schema

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
def test_openapi_has_no_multipart_upload() -> None:
    paths = load_openapi()["paths"]
    for path, ops in paths.items():
        if not isinstance(ops, dict):
            continue
        for operation in ops.values():
            if not isinstance(operation, dict):
                continue
            content = (operation.get("requestBody") or {}).get("content") or {}
            assert "multipart/form-data" not in content, path
            assert "application/octet-stream" not in content, path


@pytest.mark.unit
def test_form_publish_rejects_remote_ref() -> None:
    with pytest.raises(FormValidationError):
        assert_subset_schema(
            {"type": "object", "$ref": "https://evil.example/schema.json"}
        )


@pytest.mark.unit
def test_api_does_not_fetch_arbitrary_http_from_knowledge() -> None:
    hits = []
    for path in (ROOT / "apps/api/src/itsm_api/modules/knowledge").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "httpx" in text or "urllib.request" in text:
            hits.append(path.name)
    assert hits == []


@pytest.mark.unit
def test_live_read_names_lab_ssrf_denial() -> None:
    source = (ROOT / "tests/integration/test_live_read.py").read_text(encoding="utf-8")
    assert "lab-ssrf" in source
    assert "target_not_allowed" in source
    assert "169.254.169.254" in source
