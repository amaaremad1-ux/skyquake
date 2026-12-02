from __future__ import annotations

import math
from typing import Any

import numpy as np

EARTH_RADIUS_KM = 6371.0088


def _distances_km(lat: float, lon: float, station_lats: np.ndarray, station_lons: np.ndarray) -> np.ndarray:
    p1 = math.radians(lat)
    p2 = np.radians(station_lats)
    dphi = p2 - p1
    dlambda = np.radians(station_lons - lon)
    a = np.sin(dphi / 2) ** 2 + math.cos(p1) * np.cos(p2) * np.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.clip(np.sqrt(a), 0, 1))


def coverage_analysis(
    stations: list[dict[str, Any]],
    *,
    grid_step_deg: float = 8.0,
    sensing_radius_km: float = 2500.0,
    include_virtual: bool = True,
    proposed_sites: list[dict[str, float]] | None = None,
) -> dict[str, Any]:
    """Compute modeled geometric station coverage on a global latitude/longitude grid.

    Coverage means a grid point lies within a nominal circular sensing radius of a
    station. It is NOT a probability of detection: detection depends on source
    strength, propagation, noise, sensor response, and processing.
    """
    base_stations = [
        s for s in stations if include_virtual or not bool(s.get("is_virtual"))
    ]
    proposed = proposed_sites or []
    proposed_points = [
        {
            "station_code": f"VIRTUAL-{i+1:02d}",
            "latitude": float(p["latitude"]),
            "longitude": float(p["longitude"]),
            "modalities": ["infrasound", "seismic"],
            "is_virtual": True,
            "is_synthetic": True,
        }
        for i, p in enumerate(proposed)
    ]
    all_stations = base_stations + proposed_points
    lats = np.arange(-80.0, 80.0 + grid_step_deg / 2, grid_step_deg)
    lons = np.arange(-180.0, 180.0, grid_step_deg)
    cells: list[dict[str, Any]] = []
    distances: list[np.ndarray] = []
    station_lat = np.array([float(s["latitude"]) for s in all_stations]) if all_stations else np.array([])
    station_lon = np.array([float(s["longitude"]) for s in all_stations]) if all_stations else np.array([])
    for lat in lats:
        for lon in lons:
            if station_lat.size:
                dist = _distances_km(float(lat), float(lon), station_lat, station_lon)
                within = dist <= sensing_radius_km
                count = int(within.sum())
                nearest = float(dist.min())
                modalities = set()
                for station, inside in zip(all_stations, within):
                    if inside:
                        modalities.update(station.get("modalities") or [])
                distances.append(dist)
            else:
                count, nearest, modalities = 0, 99999.0, set()
                modalities = set()
            cells.append(
                {
                    "latitude": round(float(lat), 3),
                    "longitude": round(float(lon), 3),
                    "station_count_within_radius": count,
                    "nearest_station_km": round(nearest, 1),
                    "modalities_covering": sorted(modalities),
                    "covered": count > 0,
                }
            )
    covered = sum(1 for c in cells if c["covered"])
    total = len(cells) or 1
    blind = [c for c in cells if not c["covered"]]
    multi = sum(1 for c in cells if c["station_count_within_radius"] >= 2)
    # Approximate the largest empty regions by sampling the blind cells with the
    # greatest nearest-station distance. This is an indicator, not a polygon hull.
    ranked_blind = sorted(blind, key=lambda c: c["nearest_station_km"], reverse=True)[:20]
    proposed_effect = None
    if proposed_points:
        base_analysis = coverage_analysis(
            stations,
            grid_step_deg=grid_step_deg,
            sensing_radius_km=sensing_radius_km,
            include_virtual=include_virtual,
            proposed_sites=None,
        )
        proposed_effect = {
            "newly_covered_cells": sum(
                1 for before, after in zip(base_analysis["cells"], cells) if not before["covered"] and after["covered"]
            ),
            "coverage_fraction_before": base_analysis["summary"]["coverage_fraction"],
            "coverage_fraction_after": round(covered / total, 4),
            "note": "Modeled geometric coverage change only; does not estimate real detection probability.",
        }
    feature_collection = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [c["longitude"], c["latitude"]]},
                "properties": {
                    "station_count": c["station_count_within_radius"],
                    "nearest_km": c["nearest_station_km"],
                    "covered": c["covered"],
                    "modalities": ",".join(c["modalities_covering"]),
                },
            }
            for c in cells
        ],
    }
    return {
        "cells": cells,
        "geojson": feature_collection,
        "blind_spot_indicators": ranked_blind,
        "summary": {
            "grid_step_deg": grid_step_deg,
            "sensing_radius_km": sensing_radius_km,
            "stations_included": len(base_stations),
            "virtual_stations_included": len(proposed_points),
            "grid_cells": total,
            "covered_cells": covered,
            "coverage_fraction": round(covered / total, 4),
            "redundant_coverage_fraction": round(multi / total, 4),
            "blind_cells": len(blind),
            "coverage_definition": "at least one station within the nominal circular sensing radius",
        },
        "proposed_deployment_effect": proposed_effect,
        "assumptions": [
            "Coverage is circular and distance-only; no terrain, atmospheric ducting, or source directivity is modeled.",
            "Stations are treated as having equal nominal sensitivity regardless of documented instrument differences.",
            "This output is a sensor-network design aid, not a detection probability map.",
        ],
        "limitations": [
            "Real infrasound detection has strong seasonal wind and stratospheric path dependence.",
            "Optical and satellite sensors have viewing geometry and daylight constraints that are not modeled here.",
        ],
    }
