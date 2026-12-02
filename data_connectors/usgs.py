from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from backend.config import get_settings
from .base import ConnectorResult, now_iso


async def fetch_earthquakes(
    limit: int = 10,
    start_date: str | None = None,
    end_date: str | None = None,
    min_magnitude: float | None = None,
) -> ConnectorResult:
    settings = get_settings()
    params = {
        "format": "geojson",
        "limit": min(max(limit, 1), 200),
        "orderby": "time",
    }
    if start_date:
        params["starttime"] = start_date
    if end_date:
        params["endtime"] = end_date
    if min_magnitude is not None:
        params["minmagnitude"] = min_magnitude
    headers = {"User-Agent": "SKYQUAKE-X/0.9 scientific research platform"}
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds, headers=headers) as client:
        response = await client.get(settings.usgs_event_url, params=params)
    license_text = "USGS data are generally public domain; consult USGS data policy."
    if response.status_code != 200:
        return ConnectorResult(
            source_key="usgs_earthquakes", source_name="USGS FDSN Event Web Service",
            endpoint=str(response.url), status="error" if response.status_code != 429 else "rate_limited",
            retrieved_at=now_iso(), license=license_text,
            warnings=[f"HTTP {response.status_code}: {response.text[:300]}"],
        )
    try:
        payload = response.json()
        features = payload.get("features", [])
        if not isinstance(features, list):
            raise ValueError("features is not a list")
    except Exception as exc:
        return ConnectorResult(
            source_key="usgs_earthquakes", source_name="USGS FDSN Event Web Service",
            endpoint=str(response.url), status="invalid_response", retrieved_at=now_iso(),
            license=license_text, warnings=[f"Response validation failed: {exc}"],
        )
    records = []
    for feature in features:
        try:
            props = feature.get("properties", {})
            geom = feature.get("geometry", {})
            coords = geom.get("coordinates") or [None, None, None]
            time_ms = props.get("time")
            origin = datetime.fromtimestamp(float(time_ms) / 1000.0, tz=timezone.utc).isoformat() if time_ms else None
            records.append({
                "id": feature.get("id"),
                "origin_time": origin,
                "updated": datetime.fromtimestamp(float(props["updated"]) / 1000.0, tz=timezone.utc).isoformat()
                if props.get("updated") else None,
                "title": props.get("title"),
                "magnitude": props.get("mag"),
                "magnitude_type": props.get("magType"),
                "depth_km": coords[2] if len(coords) > 2 else None,
                "longitude": coords[0],
                "latitude": coords[1],
                "place": props.get("place"),
                "event_type": "Earthquake-like (USGS catalog)",
                "url": props.get("url"),
                "source_key": "usgs_earthquakes",
                "source_url": props.get("url") or str(response.url),
                "license": license_text,
                "is_synthetic": False,
                "raw_data_type": "event catalog metadata; waveform download separate",
            })
        except (TypeError, ValueError, KeyError):
            continue
    return ConnectorResult(
        source_key="usgs_earthquakes", source_name="USGS FDSN Event Web Service",
        endpoint=str(response.url), status="ok", retrieved_at=now_iso(), records=records,
        raw_count=len(features), license=license_text,
        warnings=[] if records else ["No parseable earthquake records returned."],
        metadata={"query": params, "data_type": "event catalog metadata"},
    )
