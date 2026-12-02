"""Virtual sensor network construction for the simulation center."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .trajectory import destination_point

PRESETS = {
    "regional": {"count": 10, "min_km": 150.0, "max_km": 1800.0},
    "global": {"count": 10, "min_km": 1500.0, "max_km": 9500.0},
    "dense_local": {"count": 9, "min_km": 40.0, "max_km": 550.0},
}

KINDS = ["combined", "infrasound", "seismic", "combined", "infrasound", "seismic", "combined", "infrasound", "seismic", "combined"]


def build_network(params: dict[str, Any], scenario_type: str, seed: int = 42, overrides: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    if overrides:
        stations: list[dict[str, Any]] = []
        for index, item in enumerate(overrides[:16]):
            kind = str(item.get("station_kind") or item.get("kind") or "combined")
            if kind not in {"infrasound", "seismic", "combined"}:
                raise ValueError("Station kind must be infrasound, seismic, or combined")
            lat = float(item["latitude"])
            lon = float(item["longitude"])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("Station coordinates are out of range")
            stations.append(
                {
                    "station_code": str(item.get("station_code") or f"VS{index + 1:02d}")[:24],
                    "name": str(item.get("name") or f"Virtual station {index + 1}"),
                    "latitude": round(lat, 5),
                    "longitude": round(lon, 5),
                    "station_kind": kind,
                    "modalities": _modalities(kind),
                    "sample_rate_hz": 20.0,
                    "noise_pa": round(float(item.get("noise_pa", 0.02)), 4),
                    "noise_um_s": round(float(item.get("noise_um_s", 0.25)), 4),
                    "detection_threshold_db": round(float(item.get("detection_threshold_db", 6.0)), 2),
                    "time_accuracy_ms": round(float(item.get("time_accuracy_ms", 10.0)), 2),
                    "available": bool(item.get("available", True)),
                    "is_virtual": True,
                }
            )
        if not stations:
            raise ValueError("At least one virtual station is required")
        return stations

    preset = PRESETS.get(str(params["network_preset"]), PRESETS["regional"])
    rng = np.random.default_rng(seed + 7001)
    count = int(preset["count"])
    source_lat = float(params["initial_latitude_deg"])
    source_lon = float(params["initial_longitude_deg"])
    azimuth_offset = float(rng.uniform(0.0, 360.0))
    stations = []
    for index in range(count):
        kind = KINDS[index % len(KINDS)]
        base_azimuth = azimuth_offset + (360.0 / count) * index
        azimuth = (base_azimuth + float(rng.normal(0.0, 7.0))) % 360.0
        fraction = (index + 0.5) / count
        distance = preset["min_km"] + (preset["max_km"] - preset["min_km"]) * ((fraction * 1.618) % 1.0)
        distance *= float(rng.uniform(0.85, 1.15))
        lat, lon = destination_point(source_lat, source_lon, azimuth, distance)
        noise_pa = round(float(rng.uniform(0.008, 0.045)), 4)
        noise_um = round(float(rng.uniform(0.08, 0.6)), 4)
        stations.append(
            {
                "station_code": f"VS{index + 1:02d}",
                "name": f"Virtual {kind} station {index + 1}",
                "latitude": round(lat, 5),
                "longitude": round(lon, 5),
                "station_kind": kind,
                "modalities": _modalities(kind),
                "sample_rate_hz": 20.0,
                "noise_pa": noise_pa,
                "noise_um_s": noise_um,
                "detection_threshold_db": 6.0,
                "time_accuracy_ms": round(float(rng.uniform(5.0, 40.0)), 2),
                "available": True,
                "is_virtual": True,
                "distance_from_source_km": round(distance, 3),
            }
        )
    return stations


def _modalities(kind: str) -> list[str]:
    if kind == "infrasound":
        return ["infrasound"]
    if kind == "seismic":
        return ["seismic"]
    return ["infrasound", "seismic"]
