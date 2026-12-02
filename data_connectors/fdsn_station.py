from __future__ import annotations

import re
from datetime import datetime, timezone

import httpx

from backend.config import get_settings
from .base import ConnectorResult, now_iso


def _parse_station_text(text: str) -> list[dict]:
    records = []
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 7:
            continue
        network, station, lat, lon, elev = parts[:5]
        site, start = parts[5:7]
        try:
            records.append({
                "network": network,
                "station": station,
                "latitude": float(lat),
                "longitude": float(lon),
                "elevation_m": float(elev),
                "site_name": site,
                "start_time": start,
                "end_time": parts[7] if len(parts) > 7 else "",
            })
        except ValueError:
            continue
    return records


async def fetch_station(
    service: str,
    network: str,
    station: str,
) -> ConnectorResult:
    settings = get_settings()
    service_info = {
        "earthscope": {
            "base": settings.earthscope_station_url,
            "name": "EarthScope FDSN Station Service",
            "key": "earthscope_station",
            "license": "EarthScope data use policies apply; station metadata are openly served.",
        },
        "geofon": {
            "base": settings.geofon_station_url,
            "name": "GEOFON / EIDA FDSN Station Service",
            "key": "geofon_station",
            "license": "GEOFON data are subject to GFZ data policy; metadata openly served.",
        },
    }
    if service not in service_info:
        raise ValueError("Unsupported FDSN service")
    if not re.fullmatch(r"[A-Za-z0-9]{1,8}", network) or not re.fullmatch(r"[A-Za-z0-9*?]{1,8}", station):
        raise ValueError("Invalid FDSN network or station code")
    info = service_info[service]
    params = {"network": network, "station": station, "level": "station", "format": "text"}
    headers = {"User-Agent": "SKYQUAKE-X/0.9 scientific research platform"}
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds, headers=headers) as client:
        response = await client.get(info["base"], params=params)
    endpoint = str(response.url)
    if response.status_code != 200:
        return ConnectorResult(
            source_key=info["key"], source_name=info["name"], endpoint=endpoint,
            status="error" if response.status_code != 429 else "rate_limited",
            retrieved_at=now_iso(), license=info["license"],
            warnings=[f"HTTP {response.status_code}: {response.text[:240]}"],
        )
    records = _parse_station_text(response.text)
    for record in records:
        record.update({
            "source_key": info["key"],
            "source_name": info["name"],
            "source_url": endpoint,
            "license": info["license"],
            "is_synthetic": False,
            "raw_data_type": "FDSN station metadata",
            "retrieved_at": now_iso(),
        })
    warnings = []
    if not records:
        warnings.append("The station service returned no parseable station epochs.")
    # Select the most recent epoch; historical epochs remain visible in raw response metadata.
    records.sort(key=lambda r: r.get("start_time", ""), reverse=True)
    latest = [records[0]] if records else []
    return ConnectorResult(
        source_key=info["key"], source_name=info["name"], endpoint=endpoint,
        status="ok", retrieved_at=now_iso(), records=latest, raw_count=len(records),
        license=info["license"], warnings=warnings,
        metadata={
            "query": params,
            "data_type": "station metadata",
            "historical_epoch_count": len(records),
            "note": "Latest epoch selected for normalized output; source may have many epochs.",
        },
    )
