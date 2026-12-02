from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from backend.config import get_settings
from .base import ConnectorResult, now_iso

SOURCE = {
    "key": "nasa_cneos",
    "name": "NASA/JPL CNEOS Fireball Data API",
    "url": "https://ssd-api.jpl.nasa.gov/fireball.api",
    "docs": "https://ssd-api.jpl.nasa.gov/doc/fireball.html",
    "license": "NASA/JPL public data; consult the official API documentation for use terms.",
    "coverage": "Global fireball detections from space-based sensors; event metadata, not raw waveforms.",
}


async def fetch_fireballs(limit: int = 10, date_min: str | None = None, date_max: str | None = None) -> ConnectorResult:
    settings = get_settings()
    params: dict[str, Any] = {"limit": min(max(limit, 1), 200)}
    if date_min:
        params["date-min"] = date_min
    if date_max:
        params["date-max"] = date_max
    headers = {"User-Agent": "SKYQUAKE-X/0.9 scientific research platform"}
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds, headers=headers) as client:
        response = await client.get(settings.nasa_cneos_url, params=params)
    if response.status_code == 429:
        return ConnectorResult(
            source_key=SOURCE["key"], source_name=SOURCE["name"], endpoint=str(response.url),
            status="rate_limited", retrieved_at=now_iso(), license=SOURCE["license"],
            warnings=["The service returned HTTP 429; no records were imported."],
        )
    if response.status_code != 200:
        return ConnectorResult(
            source_key=SOURCE["key"], source_name=SOURCE["name"], endpoint=str(response.url),
            status="error", retrieved_at=now_iso(), license=SOURCE["license"],
            warnings=[f"HTTP {response.status_code}: {response.text[:300]}"],
        )
    try:
        payload = response.json()
        fields = payload["fields"]
        rows = payload["data"]
        if not isinstance(fields, list) or not isinstance(rows, list):
            raise ValueError("unexpected field/data shape")
    except Exception as exc:
        return ConnectorResult(
            source_key=SOURCE["key"], source_name=SOURCE["name"], endpoint=str(response.url),
            status="invalid_response", retrieved_at=now_iso(), license=SOURCE["license"],
            warnings=[f"Response validation failed: {exc}"],
        )
    records = []
    for row in rows:
        if not isinstance(row, list):
            continue
        values = dict(zip(fields, row))
        try:
            date_text = values["date"].replace(" ", "T") + "Z"
            date = datetime.fromisoformat(date_text).astimezone(timezone.utc)
            lat = float(values["lat"]) * (-1 if str(values.get("lat-dir", "")).upper() == "S" else 1)
            lon = float(values["lon"]) * (-1 if str(values.get("lon-dir", "")).upper() == "W" else 1)
            records.append({
                "date": date.isoformat(),
                "latitude": lat,
                "longitude": lon,
                "altitude_km": _float_or_none(values.get("alt")),
                "velocity_km_s": _float_or_none(values.get("vel")),
                "radiated_energy_kt_tnt": _float_or_none(values.get("energy")),
                "impact_energy_kt_tnt": _float_or_none(values.get("impact-e")),
                "raw_fields": values,
                "source_key": SOURCE["key"],
                "source_url": SOURCE["url"],
                "license": SOURCE["license"],
                "retrieved_at": now_iso(),
                "is_synthetic": False,
                "event_type": "Fireball (CNEOS catalog)",
                "raw_data_type": "catalog metadata; no waveform",
            })
        except (KeyError, TypeError, ValueError) as exc:
            continue
    warnings = []
    if not records:
        warnings.append("The API returned no parseable fireball records for this query.")
    if not any(r.get("velocity_km_s") for r in records):
        warnings.append("Some records have no reported velocity (null in API).")
    return ConnectorResult(
        source_key=SOURCE["key"], source_name=SOURCE["name"], endpoint=str(response.url),
        status="ok", retrieved_at=now_iso(), records=records, raw_count=len(rows),
        license=SOURCE["license"], warnings=warnings,
        metadata={"fields": fields, "query": params, "data_type": "event catalog metadata"},
    )


def _float_or_none(value: Any) -> float | None:
    if value in (None, "", "null"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
