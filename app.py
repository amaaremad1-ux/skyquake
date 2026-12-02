"""Vercel entrypoint.

Vercel's FastAPI preset imports ``app`` from this module. On Vercel the
deployment bundle is read-only, so the bundled SQLite snapshot, generated
waveforms and report PDFs are copied to ``/tmp`` before the backend is
imported. All paths are then remapped to that writable directory.

Local development is unaffected: the bootstrap only runs when the ``VERCEL``
environment variable is present.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
from pathlib import Path


def _prepare_vercel_runtime() -> None:
    root = Path(__file__).resolve().parent
    runtime_data = Path(os.environ.get("SKYQUAKE_RUNTIME_DATA_DIR", "/tmp/skyquake"))
    runtime_data.mkdir(parents=True, exist_ok=True)

    bundled = root / "data"
    target_db = runtime_data / "skyquake.db"
    snapshot = bundled / "skyquake_snapshot.db"

    if not target_db.exists() and snapshot.exists():
        shutil.copy2(snapshot, target_db)
        # The snapshot was generated on the development machine, so stored
        # absolute paths (for example E:\sky\data\...) are rewritten to the
        # writable runtime directory. Files are addressed by basename inside
        # their modality subdirectory.
        connection = sqlite3.connect(target_db)
        try:
            for table, subdirectory in (("waveforms", "observations"), ("reports", "reports")):
                try:
                    rows = connection.execute(f"select id, file_path from {table}").fetchall()
                except sqlite3.Error:
                    continue
                for row_id, stored_path in rows:
                    if not stored_path:
                        continue
                    name = Path(str(stored_path).replace("\\", "/")).name
                    new_path = str(runtime_data / subdirectory / name)
                    if new_path != stored_path:
                        connection.execute(
                            f"update {table} set file_path = ? where id = ?", (new_path, row_id)
                        )
            connection.commit()
        finally:
            connection.close()

    for name in ("observations", "reports"):
        source_dir = bundled / name
        if not source_dir.is_dir():
            continue
        target_dir = runtime_data / name
        target_dir.mkdir(parents=True, exist_ok=True)
        for item in source_dir.iterdir():
            destination = target_dir / item.name
            if item.is_file() and not destination.exists():
                shutil.copy2(item, destination)

    os.environ.setdefault("DATA_DIR", str(runtime_data))
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{target_db.as_posix()}")
    os.environ.setdefault("ENVIRONMENT", "production")
    os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")
    Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)


if os.environ.get("VERCEL") or os.environ.get("SKYQUAKE_VERCEL_RUNTIME"):
    _prepare_vercel_runtime()

from backend.main import app  # noqa: E402  (import order is intentional)

__all__ = ["app"]
