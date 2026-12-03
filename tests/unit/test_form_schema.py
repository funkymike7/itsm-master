"""Non-executable form subset. Remote $ref and javascript rejected."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from itsm_api.modules.forms.types import (
    FormValidationError,
    InvalidFormError,
    assert_subset_schema,
    validate_payload,
)

ROOT = Path(__file__).resolve().parents[2]
SERVICE = ROOT / "apps/api/src/itsm_api/modules/forms/service.py"

LAB_DOCUMENT = {
    "type": "object",
    "required": ["workload"],
    "properties": {
        "workload": {"type": "string", "enum": ["ci-lab-workload", "lab-win-alpha"]},
        "notes": {"type": "string", "maxLength": 120},
    },
}


@pytest.mark.unit
def test_subset_allows_lab_schema_and_rejects_executable() -> None:
    assert_subset_schema(LAB_DOCUMENT)
    with pytest.raises(FormValidationError):
        assert_subset_schema(
            {"type": "object", "properties": {"x": {"$ref": "https://evil.example/schema.json"}}}
        )
    with pytest.raises(FormValidationError):
        assert_subset_schema(
            {
                "type": "object",
                "properties": {
                    "x": {
                        "type": "string",
                        "description": "javascript:alert(1)",
                    }
                },
            }
        )


@pytest.mark.unit
def test_payload_rejects_extra_and_executable_fields() -> None:
    validate_payload(LAB_DOCUMENT, {"workload": "ci-lab-workload"})
    with pytest.raises(InvalidFormError):
        validate_payload(
            LAB_DOCUMENT,
            {"workload": "ci-lab-workload", "eval": "javascript:alert(1)"},
        )
    with pytest.raises(InvalidFormError):
        validate_payload(LAB_DOCUMENT, {"workload": "prod-host"})


@pytest.mark.unit
def test_form_service_does_not_import_execute_or_connectors() -> None:
    tree = ast.parse(SERVICE.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
            names.add(node.module)
    forbidden = names & {"socket", "httpx", "requests", "boto3", "kubernetes", "subprocess"}
    assert not forbidden
    source = SERVICE.read_text(encoding="utf-8")
    assert "itsm_api.modules.execution" not in source
    assert "POST /executions" not in source
