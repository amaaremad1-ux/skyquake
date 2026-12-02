"""Verify migration-created tables match the SQLAlchemy metadata."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.database import Base
from backend import models  # noqa: F401

path = sys.argv[1] if len(sys.argv) > 1 else "data/_alembic_draft.db"
conn = sqlite3.connect(path)
tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version'")}
expected = set(Base.metadata.tables)
missing = expected - tables
extra = tables - expected
print(f"migration tables: {len(tables)}, metadata tables: {len(expected)}")
print(f"missing: {sorted(missing)}")
print(f"extra: {sorted(extra)}")
sys.exit(0 if not missing and not extra else 1)
