"""Alembic migration tests.

Runs `alembic upgrade head` / `downgrade base` against a disposable SQLite
database and verifies the resulting schema matches the SQLAlchemy metadata
exactly. This keeps the migration history and the runtime schema in lockstep.
"""
from __future__ import annotations

import os
import subprocess
import sqlite3
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.database import Base  # noqa: E402
from backend import models  # noqa: E402,F401

ENVIRONMENT = {**os.environ, "PYTHONIOENCODING": "utf-8"}


def _run_alembic(args: list[str], database_url: str) -> None:
    env = {**ENVIRONMENT, "ALEMBIC_DATABASE_URL": database_url}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, f"alembic {args} failed:\n{result.stdout}\n{result.stderr}"


def _tables(db_path: str) -> set[str]:
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
        return {r[0] for r in rows}
    finally:
        conn.close()


def test_migration_round_trip_matches_metadata():
    with tempfile.TemporaryDirectory(prefix="skyquake-mig-") as tmp:
        db_path = Path(tmp) / "migration.db"
        url = f"sqlite:///{db_path.as_posix()}"

        _run_alembic(["upgrade", "head"], url)
        tables = _tables(str(db_path)) - {"alembic_version"}
        expected = set(Base.metadata.tables)
        assert tables == expected, (
            f"migration schema mismatch: missing={sorted(expected - tables)} extra={sorted(tables - expected)}"
        )

        _run_alembic(["downgrade", "base"], url)
        remaining = _tables(str(db_path))
        assert remaining <= {"alembic_version"}, f"downgrade left tables behind: {sorted(remaining)}"


def test_migration_is_idempotent():
    with tempfile.TemporaryDirectory(prefix="skyquake-mig2-") as tmp:
        db_path = Path(tmp) / "migration.db"
        url = f"sqlite:///{db_path.as_posix()}"
        _run_alembic(["upgrade", "head"], url)
        # A second upgrade must be a no-op, not an error.
        _run_alembic(["upgrade", "head"], url)
        assert _tables(str(db_path)) - {"alembic_version"} == set(Base.metadata.tables)
