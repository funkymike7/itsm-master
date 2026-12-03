#!/usr/bin/env python3
"""Build CycloneDX 1.6 from uv.lock and pnpm-lock.yaml. No stub marker."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SBOM_PATH = ROOT / ".github" / "sbom" / "itsm-master.cdx.json"
PNPM_PACKAGE = re.compile(r"^(?P<name>@?[^@]+)@(?P<version>[^(]+)")


def _pypi_components(lock: dict[str, Any]) -> list[dict[str, Any]]:
    components: list[dict[str, Any]] = []
    seen: set[str] = set()
    for package in lock.get("package", []):
        name = str(package.get("name") or "")
        version = str(package.get("version") or "")
        if not name or not version or name == "itsm-master":
            continue
        purl = f"pkg:pypi/{name}@{version}"
        if purl in seen:
            continue
        seen.add(purl)
        components.append(
            {
                "type": "library",
                "name": name,
                "version": version,
                "purl": purl,
                "bom-ref": purl,
            }
        )
    return components


def _npm_components(lock_text: str) -> list[dict[str, Any]]:
    components: list[dict[str, Any]] = []
    seen: set[str] = set()
    in_packages = False
    for raw in lock_text.splitlines():
        if raw.startswith("packages:"):
            in_packages = True
            continue
        if in_packages and raw and not raw.startswith(" "):
            break
        if not in_packages or not raw.startswith("  ") or raw.startswith("    "):
            continue
        if ":" not in raw:
            continue
        key = raw.strip().split(":", 1)[0].strip().strip("'").strip('"')
        if not key or key in {".", "apps/web"}:
            continue
        match = PNPM_PACKAGE.match(key)
        if match is None:
            continue
        name = match.group("name")
        version = match.group("version").strip()
        if not name or not version:
            continue
        encoded = name.replace("/", "%2F")
        purl = f"pkg:npm/{encoded}@{version}"
        if purl in seen:
            continue
        seen.add(purl)
        components.append(
            {
                "type": "library",
                "name": name,
                "version": version,
                "purl": purl,
                "bom-ref": purl,
            }
        )
    return components


def build_bom() -> dict[str, Any]:
    uv_lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    pnpm_text = (ROOT / "pnpm-lock.yaml").read_text(encoding="utf-8")
    components = _pypi_components(uv_lock) + _npm_components(pnpm_text)
    components.sort(key=lambda row: (row["purl"]))
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
        "metadata": {
            "timestamp": "2026-12-03T00:00:00Z",
            "tools": [
                {
                    "name": "itsm-master-sbom",
                    "version": "0.8.0-phase8",
                }
            ],
            "component": {
                "type": "application",
                "name": "itsm-master",
                "version": "0.8.0-phase8",
                "bom-ref": "pkg:github/funkymike7/itsm-master@0.8.0-phase8",
                "licenses": [{"license": {"id": "Apache-2.0"}}],
            },
        },
        "components": components,
        "dependencies": [],
    }


def write_bom(path: Path = SBOM_PATH) -> dict[str, Any]:
    bom = build_bom()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(bom, indent=2) + "\n", encoding="utf-8")
    return bom


if __name__ == "__main__":
    write_bom()
    print(f"wrote {SBOM_PATH}")
