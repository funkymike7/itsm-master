"""Map optional UCEM aliases onto the existing EventCreate body.

Does not change the unique (tenant, source, fingerprint) key. Does not
read tenant from the body. AUTO_REMEDIATION and Execute are out of scope.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from itsm_api.modules.events.types import EventValidationError, condition_fingerprint

# Lowercase UCEM names that are not in the stored severity CHECK.
SEVERITY_SYNONYMS = {
    "unknown": "info",
    "ok": "info",
}

UCEM_EXTENSION_KEYS = (
    "schema_version",
    "event_name",
    "event_type",
    "event_timestamp",
    "external_event_id",
    "short_description",
    "long_description",
    "original_message",
    "normalized_message",
    "error_code",
    "error_namespace",
    "error_name",
    "error_provider",
    "exception_type",
    "platform",
    "platform_version",
    "host",
    "host_fqdn",
    "host_id",
    "ip_address",
    "instance",
    "instance_id",
    "metric",
    "metric_id",
    "metric_value",
    "metric_unit",
    "condition_state",
    "source_system",
    "source_severity",
    "source_vendor",
    "source_product",
    "component",
    "application",
    "environment",
    "location",
    "region",
    "ci_id",
    "service_id",
)

_CLEARED_CONDITIONS = frozenset({"NORMAL", "OK"})


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _fill(dest: dict[str, Any], key: str, value: Any) -> None:
    if value is None or value == "":
        return
    current = dest.get(key)
    if current is None or current == "":
        dest[key] = value


def _episode_id(value: Any) -> UUID | None:
    text = _text(value)
    if not text:
        return None
    try:
        return UUID(text)
    except ValueError as exc:
        raise EventValidationError("episode_id must be a UUID") from exc


def adapt_event_body(body: dict[str, Any]) -> dict[str, Any]:
    """Return EventCreate fields plus extensions, episode_id, condition_fingerprint."""
    inbound = dict(body or {})
    inbound.pop("tenant_id", None)
    original_severity = _text(inbound.get("severity"))

    if not _text(inbound.get("external_id")):
        alias = _text(inbound.get("external_event_id"))
        if alias:
            inbound["external_id"] = alias
    if not _text(inbound.get("summary")):
        alias = _text(inbound.get("short_description"))
        if alias:
            inbound["summary"] = alias
    if not inbound.get("observed_at"):
        stamp = inbound.get("event_timestamp") or inbound.get("event_time")
        if stamp:
            inbound["observed_at"] = stamp
    if not _text(inbound.get("source")):
        alias = _text(inbound.get("source_system"))
        if alias:
            inbound["source"] = alias
    if not _text(inbound.get("event_class")):
        alias = _text(inbound.get("event_type"))
        if alias:
            inbound["event_class"] = alias

    severity = original_severity.lower()
    if severity in SEVERITY_SYNONYMS:
        inbound["severity"] = SEVERITY_SYNONYMS[severity]
    elif severity:
        inbound["severity"] = severity

    status = _text(inbound.get("status")).lower()
    condition = _text(inbound.get("condition_state")).upper()
    if not status:
        inbound["status"] = "cleared" if condition in _CLEARED_CONDITIONS else "open"

    resource = dict(inbound["resource"]) if isinstance(inbound.get("resource"), dict) else {}
    labels = dict(inbound["labels"]) if isinstance(inbound.get("labels"), dict) else {}
    metrics = dict(inbound["metrics"]) if isinstance(inbound.get("metrics"), dict) else {}

    # Copy UCEM identity into labels/metrics only. Resource stays caller-owned
    # so the unique fingerprint does not change.
    _fill(labels, "error_code", inbound.get("error_code"))
    _fill(labels, "error_namespace", inbound.get("error_namespace"))
    _fill(labels, "platform", inbound.get("platform"))
    _fill(labels, "host", inbound.get("host"))
    _fill(labels, "instance", inbound.get("instance"))
    _fill(labels, "metric", inbound.get("metric"))
    _fill(metrics, "name", inbound.get("metric"))
    if metrics.get("value") in (None, "") and inbound.get("metric_value") is not None:
        metrics["value"] = inbound.get("metric_value")
    _fill(metrics, "unit", inbound.get("metric_unit"))

    inbound["resource"] = resource
    inbound["labels"] = labels
    inbound["metrics"] = metrics

    extensions: dict[str, Any] = {}
    for key in UCEM_EXTENSION_KEYS:
        if key not in inbound:
            continue
        value = inbound[key]
        if value is None or value == "":
            continue
        extensions[key] = value
    if original_severity and original_severity != _text(inbound.get("severity")):
        extensions.setdefault("source_severity", original_severity)

    instance = _text(labels.get("instance") or resource.get("instance"))
    metric = _text(labels.get("metric") or metrics.get("name"))
    inbound["extensions"] = extensions
    inbound["episode_id"] = _episode_id(inbound.get("episode_id"))
    inbound["condition_fingerprint"] = condition_fingerprint(
        source=_text(inbound.get("source")),
        event_class=_text(inbound.get("event_class")),
        resource=resource,
        instance=instance,
        metric=metric,
    )
    return inbound
