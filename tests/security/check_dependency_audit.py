#!/usr/bin/env python3
"""Fail unless pip-audit / pnpm audit findings are triaged with an unexpired reason."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TRIAGE = ROOT / "docs/runbooks/audit-triage.json"


def today_utc() -> date:
    return datetime.now(UTC).date()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def pip_findings(report: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for dep in report.get("dependencies") or []:
        name = str(dep.get("name") or "")
        for vuln in dep.get("vulns") or []:
            aliases = [str(a) for a in (vuln.get("aliases") or [])]
            found.append(
                {
                    "id": str(vuln.get("id") or ""),
                    "ecosystem": "pip",
                    "package": name,
                    "aliases": aliases,
                }
            )
    return found


def pnpm_findings(report: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    advisories = report.get("advisories") or {}
    if isinstance(advisories, dict):
        for advisory in advisories.values():
            if not isinstance(advisory, dict):
                continue
            cves = [str(c) for c in (advisory.get("cves") or [])]
            ghsa = str(advisory.get("github_advisory_id") or advisory.get("id") or "")
            ident = cves[0] if cves else ghsa
            aliases = [a for a in [*cves, ghsa] if a]
            found.append(
                {
                    "id": ident,
                    "ecosystem": "pnpm",
                    "package": str(advisory.get("module_name") or advisory.get("name") or ""),
                    "aliases": aliases,
                }
            )
    vulnerabilities = report.get("vulnerabilities") or {}
    if isinstance(vulnerabilities, dict):
        for name, body in vulnerabilities.items():
            if not isinstance(body, dict):
                continue
            via = body.get("via") or []
            if not isinstance(via, list):
                via = [via]
            for item in via:
                if not isinstance(item, dict):
                    continue
                ident = str(item.get("url") or item.get("source") or item.get("title") or "")
                found.append(
                    {
                        "id": ident or str(name),
                        "ecosystem": "pnpm",
                        "package": str(name),
                        "aliases": [str(item.get("source") or "")],
                    }
                )
    return found


def normalize_ids(row: dict[str, Any]) -> set[str]:
    ids = {str(row.get("id") or "")}
    aliases = row.get("aliases") or []
    if isinstance(aliases, list):
        ids.update(str(a) for a in aliases)
    return {i for i in ids if i}


def evaluate(
    findings: list[dict[str, Any]],
    triage: dict[str, Any],
    *,
    as_of: date | None = None,
) -> list[str]:
    as_of = as_of or today_utc()
    ignored = triage.get("ignored") or []
    if not isinstance(ignored, list):
        return ["triage.ignored must be a list"]

    errors: list[str] = []
    valid_ignores: list[dict[str, Any]] = []
    for index, row in enumerate(ignored):
        if not isinstance(row, dict):
            errors.append(f"ignored[{index}] is not an object")
            continue
        required = ("id", "ecosystem", "package", "until", "reason")
        missing = [key for key in required if not row.get(key)]
        if missing:
            errors.append(f"ignored[{index}] missing {', '.join(missing)}")
            continue
        try:
            until = date.fromisoformat(str(row["until"]))
        except ValueError:
            errors.append(f"ignored[{index}] until is not YYYY-MM-DD")
            continue
        if until < as_of:
            ident = row["id"]
            loc = f"{row['ecosystem']}/{row['package']}"
            errors.append(f"expired ignore {ident} ({loc}) until {row['until']}")
            continue
        valid_ignores.append(row)

    for finding in findings:
        eco = finding.get("ecosystem")
        package = finding.get("package")
        ids = normalize_ids(finding)
        matched = False
        for row in valid_ignores:
            if row.get("ecosystem") != eco:
                continue
            if str(row.get("package")) != str(package):
                continue
            if str(row.get("id")) in ids:
                matched = True
                break
        if not matched:
            ident = finding.get("id") or "unknown"
            errors.append(f"untriaged {eco} finding {ident} in {package}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pip-json", type=Path, required=True)
    parser.add_argument("--pnpm-json", type=Path, required=True)
    parser.add_argument("--triage", type=Path, default=DEFAULT_TRIAGE)
    args = parser.parse_args()

    pip_report = load_json(args.pip_json)
    pnpm_report = load_json(args.pnpm_json)
    triage = load_json(args.triage)
    findings = pip_findings(pip_report) + pnpm_findings(pnpm_report)
    errors = evaluate(findings, triage)
    if errors:
        print("dependency audit failed:", file=sys.stderr)
        for item in errors:
            print(f"  - {item}", file=sys.stderr)
        return 1
    print(f"dependency audit ok ({len(findings)} findings, all triaged or none)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
