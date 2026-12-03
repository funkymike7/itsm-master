"""Canonical SHA-256 and package body validation. No database."""

from __future__ import annotations

import pytest

from itsm_api.modules.automation.types import (
    DIRECTORY_PREFIXES,
    PackageIntegrityError,
    PackageValidationError,
    digest_sha256,
    r0_lab_body,
    r0_lab_files,
    validate_package_body,
)


@pytest.mark.unit
def test_digest_is_stable_and_changes_when_a_file_changes() -> None:
    files = r0_lab_files(documentation="Read-only lab workload status.\n")
    for prefix in DIRECTORY_PREFIXES:
        assert any(path.startswith(prefix) for path in files)
    first = digest_sha256(files)
    second = digest_sha256(dict(files))
    assert first == second
    assert len(first) == 64
    mutated = dict(files)
    mutated["documentation.md"] = "tampered documentation\n"
    assert digest_sha256(mutated) != first


@pytest.mark.unit
def test_validate_computes_digest_and_rejects_mismatch() -> None:
    body = r0_lab_body(documentation="Read-only lab workload status.\n")
    cleaned = validate_package_body(body)
    assert cleaned["digest_sha256"] == digest_sha256(cleaned["files"])
    assert "artifact-signature.json" in cleaned["files"]
    assert "manifest.yaml" in cleaned["files"]
    assert cleaned["risk"] == "R0"
    assert cleaned["timeout_seconds"] == 120
    assert cleaned["rollback_applicability"] == "not_applicable"
    assert cleaned["allowed_environments"] == ["lab"]

    mismatched = dict(body)
    mismatched["digest"] = "0" * 64
    with pytest.raises(PackageIntegrityError):
        validate_package_body(mismatched)


@pytest.mark.unit
def test_non_lab_environment_and_missing_files_are_rejected() -> None:
    body = r0_lab_body(documentation="Read-only lab workload status.\n")
    prod = dict(body)
    prod["allowed_environments"] = ["production"]
    with pytest.raises(PackageValidationError, match="unsupported"):
        validate_package_body(prod)
    missing = dict(body)
    missing["files"] = {"documentation.md": "only docs"}
    with pytest.raises(PackageValidationError, match="input-schema.json"):
        validate_package_body(missing)
