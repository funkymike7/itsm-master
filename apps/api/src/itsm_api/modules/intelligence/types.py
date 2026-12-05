"""Operational definition constants. Catalogs are unpublished hypotheses."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from itsm_api.intelligence_catalogs import CATALOG_DIR

LIFECYCLE_DRAFT = "draft"
AUTO_REMEDIATION_VALUES = ("NO", "REVIEW", "CONDITIONAL")
CATALOG_SEVERITIES = ("INFO", "MAJOR", "WARNING", "CRITICAL")

# Filename family is not the knowledge UI enum.
CATALOG_FAMILIES: dict[str, tuple[str, str]] = {
    "DB_list.txt": ("database", "DB"),
    "ai_llm_list.txt": ("ai_llm", "AI"),
    "backup_list.txt": ("backup", "BAK"),
    "cicd_list.txt": ("cicd", "CICD"),
    "cloud_list.txt": ("cloud", "CLD"),
    "container_list.txt": ("container", "CTR"),
    "hardware_list.txt": ("hardware", "HW"),
    "linux_list.txt": ("linux", "LNX"),
    "middleware_list.txt": ("middleware", "MDW"),
    "monitoring_list.txt": ("monitoring", "MON"),
    "network_list.txt": ("network", "NET"),
    "security_list.txt": ("security", "SEC"),
    "storage_list.txt": ("storage", "STO"),
    "unix_list.txt": ("unix", "UNIX"),
    "virtualization_list.txt": ("virtualization", "VIRT"),
    "windows_list.txt": ("windows", "WIN"),
}

EXPECTED_FILE_COUNTS: dict[str, int] = {
    "DB_list.txt": 350,
    "ai_llm_list.txt": 55,
    "backup_list.txt": 42,
    "cicd_list.txt": 48,
    "cloud_list.txt": 49,
    "container_list.txt": 48,
    "hardware_list.txt": 39,
    "linux_list.txt": 56,
    "middleware_list.txt": 383,
    "monitoring_list.txt": 49,
    "network_list.txt": 49,
    "security_list.txt": 44,
    "storage_list.txt": 45,
    "unix_list.txt": 38,
    "virtualization_list.txt": 36,
    "windows_list.txt": 364,
}

EXPECTED_TOTAL = 1695
EXPECTED_AUTO_REMEDIATION = {"NO": 506, "REVIEW": 645, "CONDITIONAL": 544}

JOB_TYPES = (
    "unknown_event_analysis",
    "unknown_event_clustering",
    "missed_relationship_discovery",
    "rca_reevaluation",
    "historical_relationship_patterns",
    "cmdb_dependency_reevaluation",
    "vendor_documentation",
    "relationship_definition_discovery",
    "false_match_analysis",
    "remediation_outcome_analysis",
    "definition_expansion_calibration",
    "incident_resolution_learning",
)

RUN_STATUSES = (
    "PENDING",
    "LEASED",
    "RUNNING",
    "SUCCEEDED",
    "FAILED",
    "CANCELLED",
    "DEAD_LETTER",
    "BUDGET_EXHAUSTED",
)
ACTIVE_RUN_STATUSES = ("PENDING", "LEASED", "RUNNING")
PROPOSAL_STATUSES = ("DRAFT", "IN_REVIEW", "APPROVED", "REJECTED", "PUBLISHED")
REGRESSION_STATUSES = ("PENDING", "PASSED", "FAILED", "SKIPPED")
FEEDBACK_LABELS = (
    "TRUE_POSITIVE",
    "FALSE_POSITIVE",
    "TRUE_NEGATIVE",
    "FALSE_NEGATIVE",
    "ABSTAIN_OK",
    "UNKNOWN_OK",
)
INSTRUCTION_MARKERS = (
    "ignore previous instructions",
    "ignore all previous",
    "you are now",
    "system prompt",
    "publish this definition",
    "approve this proposal",
    "execute remediation",
    "disable safety",
)
LAB_SOURCE_ALLOWLIST = frozenset({"docs.lab.itsm.local", "vendor.lab.itsm.local"})

REMEDIATION_STATUSES = (
    "NOT_EVALUATED",
    "CANDIDATE",
    "AWAITING_APPROVAL",
    "APPROVED",
    "EXECUTING",
    "VERIFYING",
    "SUCCESS",
    "FAILED",
    "ROLLED_BACK",
    "REJECTED",
    "EXPIRED",
    "CANCELLED",
)
REMEDIATION_ATTEMPT_KINDS = ("EXECUTE", "VERIFY", "ROLLBACK", "BLOCKED", "DUPLICATE")
EXECUTABLE_AUTO_REMEDIATION = frozenset({"REVIEW", "CONDITIONAL"})
HIGH_CONFIDENCE_MIN = 90.0
DEFAULT_MAX_ATTEMPTS = 3
LAB_R0_TARGET = "ci-lab-workload"

HEADER_COLUMNS = (
    "PLATFORM",
    "ERROR_CODE",
    "MESSAGE_PATTERN",
    "CATEGORY",
    "DEFAULT_SEVERITY",
    "PROBABLE_CAUSE",
    "RECOMMENDED_ACTION",
    "AUTO_REMEDIATION",
)


@dataclass(frozen=True)
class CatalogRow:
    source_file: str
    line_number: int
    family: str
    family_prefix: str
    product_label: str
    error_code: str
    message_pattern: str
    category: str
    suggested_severity: str
    probable_cause: str
    recommended_action: str
    auto_remediation: str
    raw_fields: tuple[str, ...]
    row_hash: str


@dataclass(frozen=True)
class QuarantineRow:
    source_file: str
    line_number: int
    reason: str
    raw_line: str


@dataclass(frozen=True)
class ImportReport:
    accepted: int
    inserted: int
    skipped_existing: int
    quarantined: int
    batches: int


def packaged_catalog_dir() -> Path:
    return CATALOG_DIR


def catalog_files(catalog_dir: Path | None = None) -> list[Path]:
    root = catalog_dir or packaged_catalog_dir()
    return [root / name for name in CATALOG_FAMILIES]


def severity_to_stored(value: str) -> str:
    return value.strip().lower()


def raw_fields_payload(row: CatalogRow) -> dict[str, Any]:
    names = [name.lower() for name in HEADER_COLUMNS]
    return dict(zip(names, row.raw_fields, strict=True))
