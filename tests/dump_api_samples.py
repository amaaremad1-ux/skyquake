"""Dump representative API responses to a reference file for frontend development."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)
token = client.post("/api/auth/demo").json()["access_token"]
headers = {"Authorization": f"Bearer {token}"}

paths = [
    "/api/system/health",
    "/api/system/dashboard",
    "/api/system/performance",
    "/api/system/limitations",
    "/api/system/audit?limit=3",
    "/api/events?limit=1",
    "/api/events/1",
    "/api/events/1/passport",
    "/api/events/1/evidence-graph",
    "/api/events/geojson?limit=2",
    "/api/stations?include_sensors=true",
    "/api/sensors",
    "/api/sensors/health",
    "/api/observations?limit=1",
    "/api/observations/101",
    "/api/observations/101/waveform?max_points=100",
    "/api/fusion/methodology",
    "/api/coverage/analyze",
    "/api/labs",
    "/api/labs/meteor-entry",
    "/api/experiments?limit=2",
    "/api/benchmarks",
    "/api/benchmarks/1",
    "/api/benchmarks/methodology",
    "/api/monitoring/overview",
    "/api/monitoring/benchmark-history",
    "/api/competitors?limit=1",
    "/api/competitors/landscape",
    "/api/competitors/matrix",
    "/api/competitors/opportunities",
    "/api/connectors",
    "/api/datasets",
    "/api/datasets/provenance-ledger",
    "/api/research/summary",
    "/api/research/projects",
    "/api/research/notes",
    "/api/research/annotations",
    "/api/research/reviews",
    "/api/workflows",
    "/api/workflows/1",
    "/api/workflows/node-types",
    "/api/workflow-runs",
    "/api/reports",
]

output = {}
for path in paths:
    method = client.post if path.endswith("/analyze") else client.get
    if method is client.post:
        response = method(path, headers=headers, json={})
    else:
        response = method(path, headers=headers)
    body = response.json() if response.headers.get("content-type", "").startswith("application/json") else response.text[:100]
    output[path] = {"status": response.status_code, "body": body}

Path("tests/api_samples.json").write_text(json.dumps(output, indent=1, default=str), encoding="utf-8")
for path, item in output.items():
    print(item["status"], path, len(json.dumps(item["body"])))
