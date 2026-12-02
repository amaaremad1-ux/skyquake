"""Create a consistent SQLite snapshot used by the Vercel deployment.

The development database runs in WAL mode, so copying ``skyquake.db`` alone can
lose recent writes. This script uses the SQLite online-backup API to write a
single consistent file next to the live database. The Vercel bootstrap copies
that snapshot to ``/tmp`` at cold start.

Usage: .\\.venv\\Scripts\\python scripts\\prepare_vercel_snapshot.py
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "data" / "skyquake.db"
TARGET = ROOT / "data" / "skyquake_snapshot.db"


def main() -> None:
    if not SOURCE.exists():
        raise SystemExit(f"source database not found: {SOURCE}")
    if TARGET.exists():
        TARGET.unlink()
    source = sqlite3.connect(SOURCE)
    target = sqlite3.connect(TARGET)
    try:
        source.backup(target)
        target.execute("PRAGMA journal_mode=DELETE")
        counts = {
            table: target.execute(f"select count(*) from {table}").fetchone()[0]
            for table in ("events", "observations", "stations", "sensors", "reports", "waveforms")
        }
    finally:
        target.close()
        source.close()
    print(f"snapshot written: {TARGET} ({TARGET.stat().st_size / 1024 / 1024:.2f} MB)")
    print("row counts:", counts)


if __name__ == "__main__":
    main()
