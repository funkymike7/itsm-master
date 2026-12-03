"""Package layout, SHA-256 canonicalization, and validation errors.

Canonical bytes (D36): UTF-8 JSON of ``{"files": {path: text, ...}}`` where
``files`` excludes ``artifact-signature.json``, keys are sorted, and
separators are ``(",", ":")`` with ``ensure_ascii=False``. Digest is the
lowercase hex SHA-256 of those bytes. ``artifact-signature.json`` is filled
after hashing and is never itself an input to the digest.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

PACKAGE_CREATED = "package.created"
PACKAGE_REVISED = "package.revised"

LIFECYCLES = ("draft", "review", "approved_template", "retired")
RISKS = ("R0", "R1", "R2", "R3", "R4")
ENVIRONMENTS = ("lab",)
CAPABILITIES = (
    "discover_capabilities",
    "test_connection",
    "get_target_metadata",
    "collect_diagnostics",
    "validate_parameters",
    "check_preconditions",
    "simulate",
    "execute_approved_action",
    "get_execution_status",
    "validate_outcome",
    "request_rollback",
    "cancel_execution",
)
ROLLBACK = ("not_applicable", "applicable", "unknown")
REQUIRED_FILES = (
    "documentation.md",
    "input-schema.json",
    "output-schema.json",
    "prerequisites.yaml",
    "risk-assessment.json",
    "approval-policy.yaml",
)
DIRECTORY_PREFIXES = (
    "diagnostics/",
    "implementation/",
    "validation/",
    "rollback/",
    "tests/",
)
MANIFEST_PATH = "manifest.yaml"
SIGNATURE_PATH = "artifact-signature.json"
DIGEST_ALGORITHM = "sha256"
MAX_FILES = 32
MAX_FILE_BYTES = 65536
PACKAGE_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,127}$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
PATH_RE = re.compile(r"^[a-zA-Z0-9._-]+(?:/[a-zA-Z0-9._-]+)*$")


class PackageValidationError(ValueError):
    """Request body is not a valid package or revision."""


class PackageIntegrityError(PackageValidationError):
    """Client-supplied digest does not match canonical SHA-256."""


def files_for_digest(files: dict[str, str]) -> dict[str, str]:
    return {path: content for path, content in files.items() if path != SIGNATURE_PATH}


def canonical_revision_bytes(files: dict[str, str]) -> bytes:
    payload = {"files": files_for_digest(files)}
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def digest_sha256(files: dict[str, str]) -> str:
    return hashlib.sha256(canonical_revision_bytes(files)).hexdigest()


def signature_document(digest: str) -> str:
    return json.dumps(
        {"algorithm": DIGEST_ALGORITHM, "digest": digest},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _dump(value: Any) -> str:
    return json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def _require_object(name: str, raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise PackageValidationError(f"{name} must be valid JSON") from exc
    if not isinstance(raw, dict):
        raise PackageValidationError(f"{name} must be an object")
    return raw


def _string_list(name: str, raw: Any, *, allowed: tuple[str, ...]) -> list[str]:
    if raw is None:
        raise PackageValidationError(f"{name} is required")
    if not isinstance(raw, list) or not raw:
        raise PackageValidationError(f"{name} must be a non-empty array")
    items: list[str] = []
    for item in raw:
        value = str(item).strip()
        if value not in allowed:
            raise PackageValidationError(f"{name} contains unsupported value {value}")
        if value not in items:
            items.append(value)
    return items


def _validate_path(path: str) -> None:
    if path in (MANIFEST_PATH, SIGNATURE_PATH):
        return
    if not PATH_RE.match(path) or ".." in path.split("/"):
        raise PackageValidationError(f"invalid file path: {path}")


def _validate_files(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict) or not raw:
        raise PackageValidationError("files must be a non-empty object of path to text")
    if len(raw) > MAX_FILES:
        raise PackageValidationError(f"files cannot exceed {MAX_FILES} entries")
    files: dict[str, str] = {}
    for path, content in raw.items():
        key = str(path).strip()
        _validate_path(key)
        if not isinstance(content, str):
            raise PackageValidationError(f"files.{key} must be a string")
        encoded = content.encode("utf-8")
        if len(encoded) > MAX_FILE_BYTES:
            raise PackageValidationError(f"files.{key} exceeds {MAX_FILE_BYTES} bytes")
        files[key] = content
    for required in REQUIRED_FILES:
        text = files.get(required, "").strip()
        if not text:
            raise PackageValidationError(f"{required} is required")
    for name in ("input-schema.json", "output-schema.json", "risk-assessment.json"):
        _require_object(name, files[name])
    return files


def validate_package_body(body: dict[str, Any]) -> dict[str, Any]:
    package_key = str(body.get("package_key") or body.get("id") or "").strip()
    if not PACKAGE_KEY_RE.match(package_key):
        raise PackageValidationError(
            "package_key must be a lowercase slug (letters, digits, dot, underscore, hyphen)"
        )
    version = str(body.get("version") or "").strip()
    if not VERSION_RE.match(version):
        raise PackageValidationError("version must be semver major.minor.patch")
    platform = str(body.get("platform") or "").strip()
    if not platform:
        raise PackageValidationError("platform is required")
    risk = str(body.get("risk") or "").strip().upper()
    if risk not in RISKS:
        raise PackageValidationError(f"risk must be one of {', '.join(RISKS)}")
    rollback = str(body.get("rollback_applicability") or "not_applicable").strip()
    if rollback not in ROLLBACK:
        raise PackageValidationError(
            f"rollback_applicability must be one of {', '.join(ROLLBACK)}"
        )
    try:
        timeout = int(body.get("timeout_seconds", 120))
    except (TypeError, ValueError) as exc:
        raise PackageValidationError("timeout_seconds must be an integer") from exc
    if timeout < 1 or timeout > 3600:
        raise PackageValidationError("timeout_seconds must be between 1 and 3600")
    try:
        concurrency = int(body.get("concurrency", 1))
    except (TypeError, ValueError) as exc:
        raise PackageValidationError("concurrency must be an integer") from exc
    if concurrency < 1 or concurrency > 16:
        raise PackageValidationError("concurrency must be between 1 and 16")
    capabilities = _string_list(
        "allowed_capabilities", body.get("allowed_capabilities"), allowed=CAPABILITIES
    )
    environments = _string_list(
        "allowed_environments",
        body.get("allowed_environments", ["lab"]),
        allowed=ENVIRONMENTS,
    )
    compatibility = body.get("compatibility") or {"platforms": [platform]}
    if not isinstance(compatibility, dict):
        raise PackageValidationError("compatibility must be an object")
    prerequisites = body.get("prerequisites") if body.get("prerequisites") is not None else {}
    if not isinstance(prerequisites, dict):
        raise PackageValidationError("prerequisites must be an object")
    validation = body.get("validation") if body.get("validation") is not None else {}
    if not isinstance(validation, dict):
        raise PackageValidationError("validation must be an object")
    files = _validate_files(body.get("files"))
    manifest = {
        "id": package_key,
        "version": version,
        "platform": platform,
        "compatibility": compatibility,
        "allowed_capabilities": capabilities,
        "allowed_environments": environments,
        "risk": risk,
        "timeout_seconds": timeout,
        "concurrency": concurrency,
        "prerequisites": prerequisites,
        "validation": validation,
        "rollback_applicability": rollback,
    }
    files = dict(files)
    files[MANIFEST_PATH] = _dump(manifest)
    files.pop(SIGNATURE_PATH, None)
    digest = digest_sha256(files)
    supplied = body.get("digest") or body.get("digest_sha256")
    if supplied not in (None, ""):
        expected = str(supplied).strip().lower()
        if expected != digest:
            raise PackageIntegrityError("digest does not match canonical SHA-256")
    files[SIGNATURE_PATH] = signature_document(digest)
    display_id = str(body["display_id"]).strip() if body.get("display_id") else None
    return {
        "package_key": package_key,
        "version": version,
        "platform": platform,
        "compatibility": compatibility,
        "allowed_capabilities": capabilities,
        "allowed_environments": environments,
        "risk": risk,
        "timeout_seconds": timeout,
        "concurrency": concurrency,
        "prerequisites": prerequisites,
        "validation": validation,
        "rollback_applicability": rollback,
        "files": files,
        "digest_sha256": digest,
        "display_id": display_id,
    }


def r0_lab_files(*, documentation: str) -> dict[str, str]:
    """Spec §9 lab example: read-only workload status, 120s, no rollback."""
    input_schema = {
        "type": "object",
        "required": ["target_id"],
        "properties": {
            "target_id": {
                "type": "string",
                "description": "Synthetic lab workload id",
            }
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "status": {"type": "string"},
            "memory_bytes": {"type": "integer"},
            "events": {"type": "array"},
        },
    }
    return {
        "documentation.md": documentation,
        "input-schema.json": _dump(input_schema),
        "output-schema.json": _dump(output_schema),
        "prerequisites.yaml": _dump({"single_target": True, "environment": "lab"}),
        "risk-assessment.json": _dump({"risk": "R0", "state_changing": False}),
        "approval-policy.yaml": _dump({"require_g8": False, "environment": "lab"}),
        "diagnostics/README.md": "Read-only status, metrics, and events. Not executed.\n",
        "implementation/README.md": (
            "Inert draft. REM-001 never passes this payload to an adapter.\n"
        ),
        "implementation/collect.py": "# inert; not executed\n",
        "validation/README.md": "Independent validation is out of scope for REM-001.\n",
        "rollback/README.md": "Rollback is not_applicable for this R0 template.\n",
        "tests/README.md": "No live connector tests in REM-001.\n",
    }


def r0_lab_body(*, documentation: str, display_id: str | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {
        "package_key": "lab.linux.workload-status",
        "version": "1.0.0",
        "platform": "linux",
        "compatibility": {"platforms": ["linux"], "versions": ["1.0"]},
        "allowed_capabilities": [
            "get_target_metadata",
            "collect_diagnostics",
            "get_execution_status",
        ],
        "allowed_environments": ["lab"],
        "risk": "R0",
        "timeout_seconds": 120,
        "concurrency": 1,
        "prerequisites": {"single_target": True},
        "validation": {"mode": "independent_read"},
        "rollback_applicability": "not_applicable",
        "files": r0_lab_files(documentation=documentation),
    }
    if display_id:
        body["display_id"] = display_id
    return body
