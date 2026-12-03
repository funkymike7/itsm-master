from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.yml"


@pytest.mark.unit
def test_compose_publishes_only_loopback() -> None:
    text = COMPOSE.read_text(encoding="utf-8")
    port_lines = [
        line.strip()
        for line in text.splitlines()
        if re.search(r'^\s*-\s*["\']?\d', line) or re.search(r'^\s*-\s*["\']?0\.0\.0\.0:', line)
    ]
    assert port_lines, "expected published ports in docker-compose.yml"
    for line in port_lines:
        assert "127.0.0.1:" in line, f"port must bind loopback: {line}"
        assert "0.0.0.0:" not in line, f"must not bind all interfaces: {line}"


@pytest.mark.unit
def test_compose_optional_services_stay_off() -> None:
    lines = [
        line
        for line in COMPOSE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    body = "\n".join(lines).lower()
    assert "\n  postgres:" in f"\n{body}" or "postgres:" in body
    assert "\n  api:" in f"\n{body}" or body.startswith("api:") or "\n  api:" in f"\n{body}"
    assert "keycloak:" in body
    assert "rabbitmq:" in body
    for forbidden in ("valkey", "grafana", "minio", "ollama"):
        assert f"{forbidden}:" not in body
