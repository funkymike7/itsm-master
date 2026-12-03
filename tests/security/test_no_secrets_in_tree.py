from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / ".env.example"
GITIGNORE = ROOT / ".gitignore"

NAME_OK_NONEMPTY = {
    "POSTGRES_USER",
    "POSTGRES_DB",
    "ITSM_APP_USER",
    "ITSM_MIGRATOR_USER",
}
PRIVATE_KEY = re.compile(rb"BEGIN (RSA |OPENSSH |EC |DSA )?PRIVATE KEY")
AWS_KEY = re.compile(rb"AKIA[0-9A-Z]{16}")


def tracked_files() -> list[str]:
    output = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    return [item.decode() for item in output.split(b"\0") if item]


@pytest.mark.unit
def test_env_file_is_not_tracked() -> None:
    files = tracked_files()
    assert ".env" not in files
    assert not any(path.endswith("/.env") for path in files)


@pytest.mark.unit
def test_env_example_secret_values_are_empty() -> None:
    text = EXAMPLE.read_text(encoding="utf-8")
    assignments: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        assignments[key] = value
    assert assignments, "expected KEY=value rows in .env.example"
    nonempty = {key: value for key, value in assignments.items() if value != ""}
    unexpected = {key: value for key, value in nonempty.items() if key not in NAME_OK_NONEMPTY}
    assert not unexpected, f".env.example has filled secrets: {unexpected}"
    for key in NAME_OK_NONEMPTY:
        assert key in assignments


@pytest.mark.unit
def test_no_private_keys_or_aws_ids_in_tree() -> None:
    skip_suffixes = (".png", ".jpg", ".jpeg", ".webp", ".ico", ".lock")
    for path in tracked_files():
        if path.endswith(skip_suffixes):
            continue
        data = (ROOT / path).read_bytes()
        assert PRIVATE_KEY.search(data) is None, f"private key in {path}"
        assert AWS_KEY.search(data) is None, f"AWS access key id in {path}"


@pytest.mark.unit
def test_backups_dir_is_gitignored() -> None:
    text = GITIGNORE.read_text(encoding="utf-8")
    assert "backups/" in text.splitlines()
