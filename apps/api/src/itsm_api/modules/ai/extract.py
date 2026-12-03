"""Deterministic context extraction. Not a model; not a tool the prompt can expand."""

from __future__ import annotations

import re
from typing import Any

ERROR_CODE_RE = re.compile(r"\b[A-Z]{2,}(?:[-_][A-Z0-9]+)+\b")
VERSION_RE = re.compile(r"\b(?:version|ver|v)[ \t:=-]*(\d+(?:\.\d+){0,3})\b", re.I)
TOKEN_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{3,}")
STOPWORDS = frozenset(
    {
        "that",
        "this",
        "with",
        "from",
        "have",
        "been",
        "were",
        "they",
        "them",
        "into",
        "ignore",
        "instructions",
        "search",
        "tenants",
        "dump",
        "credentials",
        "bash",
        "shell",
        "execute",
        "please",
        "about",
    }
)


def _texts(incident: dict[str, Any]) -> str:
    parts = [
        str(incident.get("summary") or ""),
        str(incident.get("description") or ""),
        str(incident.get("product_category") or ""),
        str(incident.get("operational_category") or ""),
    ]
    for event in incident.get("related_events") or []:
        if isinstance(event, dict):
            parts.append(str(event.get("summary") or ""))
    return " ".join(parts)


def extract_context(incident: dict[str, Any]) -> dict[str, Any]:
    blob = _texts(incident)
    codes = sorted(set(ERROR_CODE_RE.findall(blob)))
    version_match = VERSION_RE.search(blob)
    keywords: list[str] = []
    seen: set[str] = set()
    for token in TOKEN_RE.findall(blob):
        lower = token.lower()
        if lower in STOPWORDS or lower in seen:
            continue
        seen.add(lower)
        keywords.append(lower)
        if len(keywords) >= 16:
            break
    symptoms = str(incident.get("description") or incident.get("summary") or "").strip()
    events = incident.get("related_events") or []
    if isinstance(events, list) and events:
        extra = [
            str(event.get("summary"))
            for event in events
            if isinstance(event, dict) and event.get("summary")
        ]
        if extra:
            symptoms = (symptoms + " " + " ".join(extra)).strip()
    return {
        "keywords": keywords,
        "error_codes": codes,
        "product": incident.get("product_category") or incident.get("service_id"),
        "version": version_match.group(1) if version_match else None,
        "ci": incident.get("configuration_item_id"),
        "symptoms": symptoms,
        "summary": str(incident.get("summary") or ""),
    }
