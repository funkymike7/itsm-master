#!/usr/bin/env python3
"""Create lab users from environment passwords. Idempotent. No secrets in git."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

REALM = "itsm"
USERS = (
    {
        "username": "alpha.agent",
        "email": "alpha.agent@lab.itsm.local",
        "password_env": "LAB_ALPHA_AGENT_PASSWORD",
        "tenant_id": "a1fa0000-0000-4000-8000-000000000001",
        "group": "tenant-alpha",
        "role": "engineer",
    },
    {
        "username": "alpha.admin",
        "email": "alpha.admin@lab.itsm.local",
        "password_env": "LAB_ALPHA_ADMIN_PASSWORD",
        "tenant_id": "a1fa0000-0000-4000-8000-000000000001",
        "group": "tenant-alpha",
        "role": "tenant_admin",
    },
    {
        "username": "beta.agent",
        "email": "beta.agent@lab.itsm.local",
        "password_env": "LAB_BETA_AGENT_PASSWORD",
        "tenant_id": "b2eb0000-0000-4000-8000-000000000002",
        "group": "tenant-beta",
        "role": "engineer",
    },
)


def env(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise SystemExit(f"{name} is required")
    return value


def request(
    method: str,
    url: str,
    *,
    token: str | None = None,
    data: dict | None = None,
    form: dict[str, str] | None = None,
) -> tuple[int, bytes, dict[str, str]]:
    headers: dict[str, str] = {}
    body: bytes | None = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if form is not None:
        body = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return response.status, response.read(), dict(response.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), dict(exc.headers)


def wait_for_realm(base: str) -> None:
    url = f"{base}/realms/{REALM}"
    for _ in range(60):
        status, _, _ = request("GET", url)
        if status == 200:
            return
        time.sleep(3)
    raise SystemExit(f"realm {REALM} did not become ready at {url}")


def admin_token(base: str, username: str, password: str) -> str:
    status, raw, _ = request(
        "POST",
        f"{base}/realms/master/protocol/openid-connect/token",
        form={
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": username,
            "password": password,
        },
    )
    if status != 200:
        raise SystemExit(f"admin token failed: {status} {raw.decode()}")
    return json.loads(raw)["access_token"]


def json_body(raw: bytes) -> object:
    if not raw:
        return None
    return json.loads(raw)


def find_user_id(base: str, token: str, username: str) -> str | None:
    q = urllib.parse.urlencode({"username": username, "exact": "true"})
    status, raw, _ = request("GET", f"{base}/admin/realms/{REALM}/users?{q}", token=token)
    if status != 200:
        raise SystemExit(f"list users failed: {status}")
    users = json_body(raw)
    if not isinstance(users, list) or not users:
        return None
    return str(users[0]["id"])


def group_id(base: str, token: str, name: str) -> str:
    status, raw, _ = request("GET", f"{base}/admin/realms/{REALM}/groups", token=token)
    if status != 200:
        raise SystemExit(f"list groups failed: {status}")
    groups = json_body(raw)
    if not isinstance(groups, list):
        raise SystemExit("groups response was not a list")
    for group in groups:
        if group.get("name") == name:
            return str(group["id"])
    raise SystemExit(f"group {name} is missing; import realm-itsm.json")


def realm_role(base: str, token: str, name: str) -> dict:
    status, raw, _ = request("GET", f"{base}/admin/realms/{REALM}/roles/{name}", token=token)
    if status != 200:
        raise SystemExit(f"role {name} missing: {status}")
    role = json_body(raw)
    if not isinstance(role, dict):
        raise SystemExit(f"role {name} missing")
    return role


def ensure_user(base: str, token: str, spec: dict[str, str]) -> None:
    password = env(spec["password_env"])
    uid = find_user_id(base, token, spec["username"])
    payload = {
        "username": spec["username"],
        "email": spec["email"],
        "firstName": spec["username"].split(".", 1)[0].title(),
        "lastName": spec["username"].split(".", 1)[-1].title(),
        "enabled": True,
        "emailVerified": True,
        "requiredActions": [],
        "attributes": {"tenant_id": [spec["tenant_id"]]},
    }
    if uid is None:
        status, raw, headers = request(
            "POST", f"{base}/admin/realms/{REALM}/users", token=token, data=payload
        )
        if status not in {201, 204}:
            raise SystemExit(f"create {spec['username']} failed: {status} {raw.decode()}")
        location = headers.get("Location") or headers.get("location") or ""
        uid = location.rstrip("/").split("/")[-1]
        if not uid:
            uid = find_user_id(base, token, spec["username"])
    else:
        status, raw, _ = request(
            "PUT",
            f"{base}/admin/realms/{REALM}/users/{uid}",
            token=token,
            data=payload,
        )
        if status not in {204, 200}:
            raise SystemExit(f"update {spec['username']} failed: {status} {raw.decode()}")
    if not uid:
        raise SystemExit(f"could not resolve id for {spec['username']}")

    status, raw, _ = request(
        "PUT",
        f"{base}/admin/realms/{REALM}/users/{uid}/reset-password",
        token=token,
        data={"type": "password", "temporary": False, "value": password},
    )
    if status not in {204, 200}:
        raise SystemExit(f"password for {spec['username']} failed: {status} {raw.decode()}")

    gid = group_id(base, token, spec["group"])
    status, raw, _ = request(
        "PUT",
        f"{base}/admin/realms/{REALM}/users/{uid}/groups/{gid}",
        token=token,
        data={},
    )
    if status not in {204, 200, 409}:
        raise SystemExit(f"group join {spec['username']} failed: {status} {raw.decode()}")

    role = realm_role(base, token, spec["role"])
    status, raw, _ = request(
        "POST",
        f"{base}/admin/realms/{REALM}/users/{uid}/role-mappings/realm",
        token=token,
        data=[role],
    )
    if status not in {204, 200, 409}:
        raise SystemExit(f"role mapping {spec['username']} failed: {status} {raw.decode()}")
    print(f"ensured user {spec['username']}")


def main() -> None:
    base = env("KEYCLOAK_INTERNAL_URL").rstrip("/")
    admin_user = env("KEYCLOAK_ADMIN")
    admin_password = env("KEYCLOAK_ADMIN_PASSWORD")
    wait_for_realm(base)
    token = admin_token(base, admin_user, admin_password)
    for spec in USERS:
        ensure_user(base, token, spec)
    print("keycloak lab users ready")


if __name__ == "__main__":
    main()
