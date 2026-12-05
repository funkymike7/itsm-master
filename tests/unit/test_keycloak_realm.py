from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REALM = ROOT / "infrastructure/docker/keycloak/realm-itsm.json"


@pytest.mark.unit
def test_itsm_web_maps_realm_roles_onto_access_token() -> None:
    realm = json.loads(REALM.read_text(encoding="utf-8"))
    clients = {client["clientId"]: client for client in realm["clients"]}
    web = clients["itsm-web"]
    mappers = {mapper["name"]: mapper for mapper in web["protocolMappers"]}
    roles = mappers["realm roles"]
    assert roles["protocolMapper"] == "oidc-usermodel-realm-role-mapper"
    assert roles["config"]["claim.name"] == "realm_access.roles"
    assert roles["config"]["access.token.claim"] == "true"
    assert roles["config"]["multivalued"] == "true"
