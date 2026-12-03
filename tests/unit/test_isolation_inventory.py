"""Cache, queue, and object-store isolation inventory (ITSM-ISO-001)."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
import yaml

from itsm_api.lab import TENANT_ALPHA_ID, TENANT_BETA_ID
from itsm_api.modules.outbox.publisher import routing_key
from itsm_api.modules.outbox.service import envelope
from itsm_api.tenancy import (
    CACHE_KEY_PREFIX_TEMPLATE,
    OBJECT_KEY_PREFIX_TEMPLATE,
    cache_key,
    object_key_prefix,
    require_tenant_id,
)

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.unit
def test_cache_keys_are_tenant_prefixed() -> None:
    assert CACHE_KEY_PREFIX_TEMPLATE == "tenant:{tenant_id}:"
    alpha = cache_key(TENANT_ALPHA_ID, "session:1")
    beta = cache_key(TENANT_BETA_ID, "session:1")
    assert alpha.startswith(f"tenant:{TENANT_ALPHA_ID}:")
    assert beta.startswith(f"tenant:{TENANT_BETA_ID}:")
    assert alpha != beta
    with pytest.raises(ValueError, match="never the body"):
        cache_key(None, "session:1")
    with pytest.raises(ValueError, match="suffix is required"):
        cache_key(TENANT_ALPHA_ID, "")


@pytest.mark.unit
def test_object_prefix_matches_adr_0006() -> None:
    assert OBJECT_KEY_PREFIX_TEMPLATE == "tenant/{tenant_id}/"
    prefix = object_key_prefix(TENANT_ALPHA_ID)
    assert prefix == f"tenant/{TENANT_ALPHA_ID}/"
    assert object_key_prefix(TENANT_BETA_ID) != prefix
    with pytest.raises(ValueError, match="never the body"):
        object_key_prefix(None)


@pytest.mark.unit
def test_outbox_routing_key_and_envelope_include_tenant() -> None:
    event_id = uuid4()
    key = routing_key(TENANT_ALPHA_ID, "incident.created")
    assert key == f"itsm.{TENANT_ALPHA_ID}.incident.created"
    assert str(TENANT_BETA_ID) not in key
    body = envelope(
        event_id=event_id,
        event_type="incident.created",
        tenant_id=TENANT_ALPHA_ID,
        payload={"tenant_id": str(TENANT_BETA_ID)},
    )
    assert body["tenant_id"] == str(TENANT_ALPHA_ID)
    assert body["payload"]["tenant_id"] == str(TENANT_BETA_ID)
    require_tenant_id(TENANT_ALPHA_ID)


@pytest.mark.unit
def test_default_compose_does_not_deploy_valkey_objects_or_grafana() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    forbidden = {
        "valkey",
        "redis",
        "grafana",
        "loki",
        "prometheus",
        "seaweed",
        "seaweedfs",
        "minio",
    }
    assert forbidden.isdisjoint(services.keys())
    for spec in services.values():
        image = str(spec.get("image", "")).lower()
        assert "valkey" not in image
        assert "grafana" not in image
        assert "loki" not in image
        assert "prometheus" not in image
        assert "seaweed" not in image
        assert "minio" not in image
        profiles = spec.get("profiles") or []
        assert "obs" not in profiles
        assert "objects" not in profiles
    assert "rabbitmq" in services
