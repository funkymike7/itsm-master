from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_dotenv() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://itsm_app:lab-itsm-app@127.0.0.1:5432/itsm",
)
os.environ.setdefault(
    "DATABASE_MIGRATOR_URL",
    "postgresql+psycopg://itsm_migrator:lab-itsm-migrator@127.0.0.1:5432/itsm",
)
os.environ.setdefault(
    "POSTGRES_SUPERUSER_URL",
    "postgresql://postgres:lab-itsm-postgres@127.0.0.1:5432/itsm",
)
os.environ.setdefault("ITSM_APP_PASSWORD", "lab-itsm-app")
os.environ.setdefault("ITSM_MIGRATOR_PASSWORD", "lab-itsm-migrator")
os.environ.setdefault("POSTGRES_PASSWORD", "lab-itsm-postgres")
os.environ.setdefault("POSTGRES_USER", "postgres")
os.environ.setdefault("POSTGRES_DB", "itsm")
os.environ.setdefault("ITSM_RATE_LIMIT_POST", "100000")
os.environ.setdefault("ITSM_RATE_LIMIT_GET", "100000")


def sqlalchemy_to_psycopg(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def postgres_connectable(url: str) -> bool:
    try:
        import psycopg

        with psycopg.connect(url, connect_timeout=3) as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        return False


@pytest.fixture(scope="session")
def migrated_database() -> Iterator[None]:
    super_url = os.environ["POSTGRES_SUPERUSER_URL"]
    if not postgres_connectable(super_url):
        pytest.skip("PostgreSQL is not reachable on loopback; start compose postgres")

    env = os.environ.copy()
    env.setdefault("PGHOST", "127.0.0.1")
    env.setdefault("PGPORT", "5432")
    env.setdefault("PGUSER", env.get("POSTGRES_USER", "postgres"))
    env.setdefault("PGPASSWORD", env["POSTGRES_PASSWORD"])
    env.setdefault("PGDATABASE", env.get("POSTGRES_DB", "itsm"))
    subprocess.run(
        ["bash", str(ROOT / "infrastructure/docker/postgres/init.sh")],
        check=True,
        env=env,
        cwd=ROOT,
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            str(ROOT / "migrations/alembic.ini"),
            "upgrade",
            "head",
        ],
        check=True,
        env=env,
        cwd=ROOT,
    )
    from itsm_api.devseed import seed

    seed(os.environ["DATABASE_MIGRATOR_URL"])
    yield
