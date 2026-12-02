from __future__ import annotations

import json
import logging
import time
import uuid
from collections import Counter, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Request

LOGGER_NAME = "skyquake"


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("request_id", "method", "path", "status_code", "duration_ms", "client", "event"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    if logger.handlers:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.propagate = False


class RequestMetrics:
    def __init__(self, max_samples: int = 600) -> None:
        self.started_at = datetime.now(timezone.utc)
        self.total_requests = 0
        self.total_errors = 0
        self.samples: deque[dict[str, Any]] = deque(maxlen=max_samples)
        self.path_counts: Counter[str] = Counter()
        self.status_counts: Counter[int] = Counter()

    def record(self, method: str, path: str, status_code: int, duration_ms: float) -> None:
        self.total_requests += 1
        if status_code >= 500:
            self.total_errors += 1
        self.status_counts[status_code] += 1
        # Collapse numeric identifiers so metrics remain bounded.
        collapsed = "/".join(":id" if segment.isdigit() else segment for segment in path.split("/"))
        self.path_counts[f"{method} {collapsed}"] += 1
        self.samples.append(
            {
                "method": method,
                "path": collapsed,
                "status_code": status_code,
                "duration_ms": round(duration_ms, 2),
                "at": datetime.now(timezone.utc).isoformat(),
            }
        )

    def snapshot(self) -> dict[str, Any]:
        durations = sorted(s["duration_ms"] for s in self.samples)
        p50 = durations[len(durations) // 2] if durations else 0.0
        p95 = durations[min(len(durations) - 1, int(len(durations) * 0.95))] if durations else 0.0
        uptime = (datetime.now(timezone.utc) - self.started_at).total_seconds()
        status = dict(sorted(self.status_counts.items()))
        return {
            "started_at": self.started_at.isoformat(),
            "uptime_seconds": round(uptime, 2),
            "total_requests": self.total_requests,
            "server_error_count": self.total_errors,
            "requests_per_minute": round(self.total_requests / max(uptime / 60, 1e-9), 2),
            "latency_ms": {"p50": round(p50, 2), "p95": round(p95, 2), "samples": len(durations)},
            "status_counts": status,
            "top_paths": self.path_counts.most_common(10),
            "recent": list(self.samples)[-40:],
            "provenance": "Measured in-process for this SKYQUAKE X server process only.",
        }


def request_id(request: Request) -> str:
    existing = request.headers.get("x-request-id", "").strip()
    return existing[:120] if existing else uuid.uuid4().hex[:16]


def data_dir_size(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def time_ms() -> float:
    return time.perf_counter() * 1000.0
