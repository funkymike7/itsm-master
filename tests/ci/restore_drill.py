#!/usr/bin/env python3
"""Lab pg_dump / pg_restore into a second database. Dumps stay off git and CI artifacts."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse, urlunparse

_DB_NAME = re.compile(r"^[a-z][a-z0-9_]{0,62}$")

ROOT = Path(__file__).resolve().parents[2]
RESTORE_DB = os.environ.get("ITSM_RESTORE_DB", "itsm_restore")
SOURCE_DB = os.environ.get("POSTGRES_DB", "itsm")
CONTAINER_DUMP = "/tmp/itsm-lab-restore.dump"


class RestoreError(RuntimeError):
    pass


def with_dbname(url: str, dbname: str) -> str:
    driver = ""
    work = url
    if work.startswith("postgresql+psycopg://"):
        driver = "postgresql+psycopg://"
        work = "postgresql://" + work.removeprefix("postgresql+psycopg://")
    parsed = urlparse(work)
    replaced = parsed._replace(path="/" + dbname)
    out = urlunparse(replaced)
    if driver:
        return driver + out.removeprefix("postgresql://")
    return out


def postgres_container() -> str | None:
    compose = subprocess.run(
        ["docker", "compose", "ps", "-q", "postgres"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if compose.returncode == 0:
        ident = compose.stdout.strip().splitlines()
        if ident:
            return ident[0]
    ps = subprocess.run(
        ["docker", "ps", "--format", "{{.ID}}\t{{.Image}}\t{{.Names}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if ps.returncode != 0:
        return None
    for line in ps.stdout.splitlines():
        lower = line.lower()
        if "pgvector" in lower or "postgres" in lower:
            return line.split("\t", 1)[0]
    return None


def _run(cmd: list[str], *, stdin: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    result = subprocess.run(cmd, input=stdin, capture_output=True, check=False)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or b"").decode("utf-8", "replace")
        raise RestoreError(f"{' '.join(cmd)}\n{detail}")
    return result


def _ident(name: str) -> str:
    if _DB_NAME.fullmatch(name) is None:
        raise RestoreError(f"refusing database name {name!r}")
    return name


def dump_and_restore(*, source_db: str = SOURCE_DB, dest_db: str = RESTORE_DB) -> str:
    """Dump source_db and restore into dest_db on the same cluster. Return dest_db."""
    source_db = _ident(source_db)
    dest_db = _ident(dest_db)
    if dest_db == source_db:
        raise RestoreError("restore target must be a second database, not the live lab name")
    user = os.environ.get("POSTGRES_USER", "postgres")
    container = postgres_container()
    if container:
        _dump_restore_in_container(container, user=user, source_db=source_db, dest_db=dest_db)
        return dest_db
    if shutil.which("pg_dump") is None or shutil.which("pg_restore") is None:
        raise RestoreError("pg_dump/pg_restore not on PATH and no postgres container")
    _dump_restore_on_host(user=user, source_db=source_db, dest_db=dest_db)
    return dest_db


def prepare_destination(dest_db: str) -> None:
    import psycopg

    dest_db = _ident(dest_db)
    admin = with_dbname(os.environ["POSTGRES_SUPERUSER_URL"], "postgres")
    app_user = os.environ.get("ITSM_APP_USER", "itsm_app")
    migrator_user = os.environ.get("ITSM_MIGRATOR_USER", "itsm_migrator")
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(
            """
            SELECT pg_terminate_backend(pid)
            FROM pg_stat_activity
            WHERE datname = %s AND pid <> pg_backend_pid()
            """,
            (dest_db,),
        )
        conn.execute(f"DROP DATABASE IF EXISTS {dest_db}")
        conn.execute(f"CREATE DATABASE {dest_db}")
        conn.execute(f"GRANT CONNECT ON DATABASE {dest_db} TO {app_user}, {migrator_user}")


def drop_destination(dest_db: str) -> None:
    import psycopg

    dest_db = _ident(dest_db)
    admin = with_dbname(os.environ["POSTGRES_SUPERUSER_URL"], "postgres")
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(
            """
            SELECT pg_terminate_backend(pid)
            FROM pg_stat_activity
            WHERE datname = %s AND pid <> pg_backend_pid()
            """,
            (dest_db,),
        )
        conn.execute(f"DROP DATABASE IF EXISTS {dest_db}")


def _dump_restore_in_container(
    container: str, *, user: str, source_db: str, dest_db: str
) -> None:
    prepare_destination(dest_db)
    try:
        _run(
            [
                "docker",
                "exec",
                container,
                "pg_dump",
                "-Fc",
                "-U",
                user,
                "-d",
                source_db,
                "-f",
                CONTAINER_DUMP,
            ]
        )
        _run(
            [
                "docker",
                "exec",
                container,
                "pg_restore",
                "-U",
                user,
                "-d",
                dest_db,
                "--no-owner",
                "--exit-on-error",
                CONTAINER_DUMP,
            ]
        )
    finally:
        subprocess.run(
            ["docker", "exec", container, "rm", "-f", CONTAINER_DUMP],
            check=False,
            capture_output=True,
        )


def _dump_restore_on_host(*, user: str, source_db: str, dest_db: str) -> None:
    host = os.environ.get("PGHOST", "127.0.0.1")
    port = os.environ.get("PGPORT", "5432")
    env = os.environ.copy()
    env.setdefault("PGPASSWORD", os.environ.get("POSTGRES_PASSWORD", ""))
    prepare_destination(dest_db)
    handle = tempfile.NamedTemporaryFile(prefix="itsm-restore-", suffix=".dump", delete=False)
    path = handle.name
    handle.close()
    try:
        dump = subprocess.run(
            [
                "pg_dump",
                "-Fc",
                "-h",
                host,
                "-p",
                port,
                "-U",
                user,
                "-d",
                source_db,
                "-f",
                path,
            ],
            env=env,
            capture_output=True,
            check=False,
        )
        if dump.returncode != 0:
            raise RestoreError(dump.stderr.decode("utf-8", "replace"))
        restore = subprocess.run(
            [
                "pg_restore",
                "-h",
                host,
                "-p",
                port,
                "-U",
                user,
                "-d",
                dest_db,
                "--no-owner",
                "--exit-on-error",
                path,
            ],
            env=env,
            capture_output=True,
            check=False,
        )
        if restore.returncode != 0:
            raise RestoreError(restore.stderr.decode("utf-8", "replace"))
    finally:
        Path(path).unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-db",
        default=SOURCE_DB,
        help="Database to dump (default: itsm)",
    )
    parser.add_argument(
        "--dest-db",
        default=RESTORE_DB,
        help="Second database to restore into (default: itsm_restore)",
    )
    args = parser.parse_args()
    try:
        dest = dump_and_restore(source_db=args.source_db, dest_db=args.dest_db)
    except RestoreError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"restored {args.source_db} -> {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
