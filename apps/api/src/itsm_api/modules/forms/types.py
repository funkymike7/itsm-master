"""Non-executable JSON Schema subset for catalog form revisions."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any
from uuid import UUID

CREATED = "form.revision_created"
PUBLISHED = "form.revision_published"

LIFECYCLES = ("draft", "published", "retired")
ALLOWED_TYPES = frozenset({"object", "string", "number", "integer", "boolean", "array", "null"})
ALLOWED_FORMATS = frozenset({"email", "date", "date-time", "uuid"})
ALLOWED_KEYS = frozenset(
    {
        "type",
        "properties",
        "required",
        "enum",
        "const",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "minLength",
        "maxLength",
        "minItems",
        "maxItems",
        "pattern",
        "items",
        "additionalProperties",
        "if",
        "then",
        "else",
        "title",
        "description",
        "default",
        "format",
    }
)
FORBIDDEN_KEYS = frozenset(
    {
        "$ref",
        "$dynamicRef",
        "$recursiveRef",
        "$id",
        "$anchor",
        "$defs",
        "$schema",
        "definitions",
        "oneOf",
        "anyOf",
        "allOf",
        "not",
        "unevaluatedProperties",
        "patternProperties",
        "propertyNames",
        "dependencies",
        "dependentSchemas",
        "dependentRequired",
        "contentMediaType",
        "contentEncoding",
        "contentSchema",
        "prefixItems",
        "contains",
        "ifThen",
    }
)
_PROPERTY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
_FORBIDDEN_FRAGMENTS = (
    "javascript:",
    "vbscript:",
    "data:",
    "__import__",
    "eval(",
    "function(",
    "expression:",
    "{{",
    "<%",
    "://",
)
_MAX_DEPTH = 8
_MAX_PROPS = 50
_MAX_PATTERN = 128


class FormValidationError(ValueError):
    code = "invalid_request"
    http_status = 400
    title = "Bad Request"


class InvalidFormError(ValueError):
    code = "invalid_form"
    http_status = 400
    title = "Bad Request"


class TransitionError(ValueError):
    code = "invalid_transition"
    http_status = 409
    title = "Conflict"


class IdentityUnavailableError(RuntimeError):
    code = "identity_unavailable"
    http_status = 503
    title = "Service Unavailable"


class AuditUnavailableError(RuntimeError):
    code = "audit_unavailable"
    http_status = 503
    title = "Service Unavailable"


def _reject_executable_text(value: str, *, error: type[Exception]) -> None:
    lowered = value.lower()
    if any(fragment in lowered for fragment in _FORBIDDEN_FRAGMENTS):
        raise error("form document must not contain executable expressions or remote refs")


def _as_types(raw: Any) -> tuple[str, ...]:
    if isinstance(raw, str):
        types = (raw,)
    elif isinstance(raw, list) and raw and all(isinstance(item, str) for item in raw):
        types = tuple(raw)
    else:
        raise FormValidationError("type must be a JSON Schema subset type")
    if any(item not in ALLOWED_TYPES for item in types):
        raise FormValidationError("type is not in the non-executable subset")
    return types


def assert_subset_schema(document: Any, *, _depth: int = 0) -> dict[str, Any]:
    """Reject remote $ref, javascript, and other executable schema features."""
    if _depth > _MAX_DEPTH:
        raise FormValidationError("form document nesting exceeds the subset limit")
    if not isinstance(document, dict):
        raise FormValidationError("form document must be a JSON object")
    for key in document:
        if key in FORBIDDEN_KEYS or str(key).startswith("$"):
            raise FormValidationError("form document contains a forbidden schema keyword")
        if key not in ALLOWED_KEYS:
            raise FormValidationError(f"form document keyword {key} is not in the subset")
        if isinstance(key, str):
            _reject_executable_text(key, error=FormValidationError)
    for value in document.values():
        if isinstance(value, str):
            _reject_executable_text(value, error=FormValidationError)
    types = _as_types(document.get("type", "object"))
    if _depth == 0 and "object" not in types:
        raise FormValidationError("root form document type must be object")
    fmt = document.get("format")
    if fmt is not None and fmt not in ALLOWED_FORMATS:
        raise FormValidationError("format is not in the non-executable subset")
    pattern = document.get("pattern")
    if pattern is not None:
        if not isinstance(pattern, str) or len(pattern) > _MAX_PATTERN:
            raise FormValidationError("pattern is not a bounded regular expression")
        try:
            re.compile(pattern)
        except re.error as exc:
            raise FormValidationError("pattern is not a valid regular expression") from exc
    required = document.get("required")
    if required is not None:
        if not isinstance(required, list) or not all(isinstance(item, str) for item in required):
            raise FormValidationError("required must be an array of property names")
        for name in required:
            if not _PROPERTY.fullmatch(name):
                raise FormValidationError("required property names must be identifiers")
    properties = document.get("properties")
    if properties is not None:
        if not isinstance(properties, dict):
            raise FormValidationError("properties must be an object")
        if len(properties) > _MAX_PROPS:
            raise FormValidationError("properties exceed the subset limit")
        for name, child in properties.items():
            if not isinstance(name, str) or not _PROPERTY.fullmatch(name):
                raise FormValidationError("property names must be identifiers")
            assert_subset_schema(child, _depth=_depth + 1)
    additional = document.get("additionalProperties", False)
    if isinstance(additional, dict):
        assert_subset_schema(additional, _depth=_depth + 1)
    elif not isinstance(additional, bool):
        raise FormValidationError("additionalProperties must be a boolean or a schema")
    items = document.get("items")
    if items is not None:
        assert_subset_schema(items, _depth=_depth + 1)
    for branch in ("if", "then", "else"):
        if branch in document:
            assert_subset_schema(document[branch], _depth=_depth + 1)
    enum = document.get("enum")
    if enum is not None:
        if not isinstance(enum, list) or not enum:
            raise FormValidationError("enum must be a non-empty array")
        if any(isinstance(item, (dict, list)) for item in enum):
            raise FormValidationError("enum values must be primitives")
    return document


def _type_ok(value: Any, allowed: tuple[str, ...]) -> bool:
    for item in allowed:
        if item == "null" and value is None:
            return True
        if item == "boolean" and isinstance(value, bool):
            return True
        if item == "integer" and isinstance(value, int) and not isinstance(value, bool):
            return True
        if item == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
            return True
        if item == "string" and isinstance(value, str):
            return True
        if item == "object" and isinstance(value, dict):
            return True
        if item == "array" and isinstance(value, list):
            return True
    return False


def _matches(schema: dict[str, Any], instance: Any) -> bool:
    try:
        validate_payload(schema, instance)
    except InvalidFormError:
        return False
    return True


def validate_payload(schema: dict[str, Any], instance: Any) -> None:
    """Validate form_values against a published subset schema. Fail closed."""
    if not isinstance(schema, dict):
        raise InvalidFormError("published form is not a valid document")
    types = _as_types(schema.get("type", "object"))
    if not _type_ok(instance, types):
        raise InvalidFormError("form_values do not match the published revision")
    if isinstance(instance, str):
        _reject_executable_text(instance, error=InvalidFormError)
        min_len = schema.get("minLength")
        max_len = schema.get("maxLength")
        if isinstance(min_len, int) and len(instance) < min_len:
            raise InvalidFormError("form_values do not match the published revision")
        if isinstance(max_len, int) and len(instance) > max_len:
            raise InvalidFormError("form_values do not match the published revision")
        pattern = schema.get("pattern")
        if isinstance(pattern, str) and re.fullmatch(pattern, instance) is None:
            raise InvalidFormError("form_values do not match the published revision")
        fmt = schema.get("format")
        if fmt == "email" and ("@" not in instance or " " in instance):
            raise InvalidFormError("form_values do not match the published revision")
        if fmt == "uuid":
            try:
                UUID(instance)
            except ValueError as exc:
                raise InvalidFormError("form_values do not match the published revision") from exc
        if fmt == "date":
            try:
                date.fromisoformat(instance)
            except ValueError as exc:
                raise InvalidFormError("form_values do not match the published revision") from exc
        if fmt == "date-time":
            try:
                datetime.fromisoformat(instance.replace("Z", "+00:00"))
            except ValueError as exc:
                raise InvalidFormError("form_values do not match the published revision") from exc
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        minimum = schema.get("minimum")
        maximum = schema.get("maximum")
        exclusive_min = schema.get("exclusiveMinimum")
        exclusive_max = schema.get("exclusiveMaximum")
        if isinstance(minimum, (int, float)) and instance < minimum:
            raise InvalidFormError("form_values do not match the published revision")
        if isinstance(maximum, (int, float)) and instance > maximum:
            raise InvalidFormError("form_values do not match the published revision")
        if isinstance(exclusive_min, (int, float)) and instance <= exclusive_min:
            raise InvalidFormError("form_values do not match the published revision")
        if isinstance(exclusive_max, (int, float)) and instance >= exclusive_max:
            raise InvalidFormError("form_values do not match the published revision")
    if "enum" in schema and instance not in schema["enum"]:
        raise InvalidFormError("form_values do not match the published revision")
    if "const" in schema and instance != schema["const"]:
        raise InvalidFormError("form_values do not match the published revision")
    if isinstance(instance, list):
        min_items = schema.get("minItems")
        max_items = schema.get("maxItems")
        if isinstance(min_items, int) and len(instance) < min_items:
            raise InvalidFormError("form_values do not match the published revision")
        if isinstance(max_items, int) and len(instance) > max_items:
            raise InvalidFormError("form_values do not match the published revision")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for item in instance:
                validate_payload(item_schema, item)
    if isinstance(instance, dict):
        for key in instance:
            if not isinstance(key, str) or not _PROPERTY.fullmatch(key):
                raise InvalidFormError("form_values contain unknown executable fields")
            _reject_executable_text(key, error=InvalidFormError)
        required = schema.get("required") or []
        for name in required:
            if name not in instance:
                raise InvalidFormError("form_values do not match the published revision")
        properties = schema.get("properties") or {}
        additional = schema.get("additionalProperties", False)
        for key, value in instance.items():
            if key in properties:
                validate_payload(properties[key], value)
                continue
            if additional is True:
                if isinstance(value, str):
                    _reject_executable_text(value, error=InvalidFormError)
                continue
            if isinstance(additional, dict):
                validate_payload(additional, value)
                continue
            raise InvalidFormError("form_values contain unknown executable fields")
    if "if" in schema:
        if _matches(schema["if"], instance):
            if "then" in schema:
                validate_payload(schema["then"], instance)
        elif "else" in schema:
            validate_payload(schema["else"], instance)
