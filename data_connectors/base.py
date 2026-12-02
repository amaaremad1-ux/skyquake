from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class ConnectorResult:
    source_key: str
    source_name: str
    endpoint: str
    status: str
    retrieved_at: str
    records: list[dict[str, Any]] = field(default_factory=list)
    license: str = ""
    warnings: list[str] = field(default_factory=list)
    raw_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    def as_dict(self) -> dict[str, Any]:
        return {
            "source_key": self.source_key,
            "source_name": self.source_name,
            "endpoint": self.endpoint,
            "status": self.status,
            "retrieved_at": self.retrieved_at,
            "records": self.records,
            "record_count": len(self.records),
            "raw_count": self.raw_count,
            "license": self.license,
            "warnings": self.warnings,
            "metadata": self.metadata,
            "is_synthetic": False,
        }


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
