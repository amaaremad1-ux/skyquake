"""Scenario schema for the Meteor Impact & Multi-Physics Simulation Center.

The 24 parameters below are simulation-engine inputs. They are deliberately
separate from the 24 existing SKYQUAKE laboratories, which remain unchanged.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

COMPOSITIONS: dict[str, dict[str, float]] = {
    "ordinary_chondrite": {
        "density_kg_m3": 3300.0,
        "strength_pa": 1.0e6,
        "ablation_s2_m2": 1.0e-8,
        "luminous_efficiency": 0.04,
    },
    "carbonaceous_chondrite": {
        "density_kg_m3": 2200.0,
        "strength_pa": 3.0e5,
        "ablation_s2_m2": 2.0e-8,
        "luminous_efficiency": 0.03,
    },
    "iron": {
        "density_kg_m3": 7800.0,
        "strength_pa": 5.0e7,
        "ablation_s2_m2": 5.0e-9,
        "luminous_efficiency": 0.06,
    },
    "cometary_ice": {
        "density_kg_m3": 600.0,
        "strength_pa": 5.0e4,
        "ablation_s2_m2": 5.0e-8,
        "luminous_efficiency": 0.02,
    },
    "custom": {
        "density_kg_m3": 3300.0,
        "strength_pa": 1.0e6,
        "ablation_s2_m2": 1.0e-8,
        "luminous_efficiency": 0.04,
    },
}

PARAMETERS: list[dict[str, Any]] = [
    {"key": "initial_latitude_deg", "label": "Initial latitude", "unit": "deg", "type": "number", "default": 43.2, "min": -90, "max": 90, "step": 0.1, "group": "Geometry"},
    {"key": "initial_longitude_deg", "label": "Initial longitude", "unit": "deg", "type": "number", "default": -81.4, "min": -180, "max": 180, "step": 0.1, "group": "Geometry"},
    {"key": "initial_altitude_km", "label": "Initial altitude", "unit": "km", "type": "number", "default": 100.0, "min": 20, "max": 250, "step": 1, "group": "Geometry"},
    {"key": "initial_velocity_km_s", "label": "Initial velocity", "unit": "km/s", "type": "number", "default": 18.5, "min": 2, "max": 72, "step": 0.1, "group": "Geometry"},
    {"key": "entry_angle_deg", "label": "Entry angle", "unit": "deg", "type": "number", "default": 35.0, "min": 3, "max": 90, "step": 0.5, "group": "Geometry"},
    {"key": "entry_azimuth_deg", "label": "Entry azimuth", "unit": "deg", "type": "number", "default": 120.0, "min": 0, "max": 360, "step": 1, "group": "Geometry"},
    {"key": "mass_kg", "label": "Meteor mass", "unit": "kg", "type": "number", "default": 5000.0, "min": 0.01, "max": 1.0e10, "step": 1, "group": "Body"},
    {"key": "radius_m", "label": "Meteor radius", "unit": "m", "type": "number", "default": 1.1, "min": 0.01, "max": 200, "step": 0.01, "group": "Body"},
    {"key": "density_kg_m3", "label": "Meteor density", "unit": "kg/m³", "type": "number", "default": 3300.0, "min": 300, "max": 9000, "step": 10, "group": "Body"},
    {"key": "composition", "label": "Meteor composition", "unit": "", "type": "select", "default": "ordinary_chondrite", "options": list(COMPOSITIONS), "group": "Body"},
    {"key": "drag_coefficient", "label": "Drag coefficient", "unit": "—", "type": "number", "default": 0.9, "min": 0.05, "max": 3.0, "step": 0.01, "group": "Body"},
    {"key": "ablation_coefficient_s2_m2", "label": "Ablation coefficient", "unit": "s²/m²", "type": "number", "default": 1.0e-8, "min": 0.0, "max": 1.0e-6, "step": 1e-9, "group": "Body"},
    {"key": "heat_transfer_coefficient", "label": "Heat-transfer coefficient", "unit": "—", "type": "number", "default": 0.1, "min": 0.005, "max": 1.0, "step": 0.005, "group": "Body"},
    {"key": "atmospheric_temperature_k", "label": "Atmospheric temperature", "unit": "K", "type": "number", "default": 288.15, "min": 150, "max": 330, "step": 0.5, "group": "Atmosphere"},
    {"key": "atmosphere_model", "label": "Atmospheric density profile", "unit": "", "type": "select", "default": "us_standard_1976", "options": ["us_standard_1976", "exponential_8km", "polar_winter"], "group": "Atmosphere"},
    {"key": "surface_pressure_pa", "label": "Atmospheric pressure profile", "unit": "Pa", "type": "number", "default": 101325.0, "min": 50000, "max": 106000, "step": 50, "group": "Atmosphere"},
    {"key": "wind_speed_m_s", "label": "Wind speed", "unit": "m/s", "type": "number", "default": 25.0, "min": 0, "max": 120, "step": 1, "group": "Atmosphere"},
    {"key": "wind_direction_deg", "label": "Wind direction", "unit": "deg", "type": "number", "default": 270.0, "min": 0, "max": 360, "step": 1, "group": "Atmosphere"},
    {"key": "fragmentation_threshold_pa", "label": "Fragmentation threshold", "unit": "Pa", "type": "number", "default": 1.0e6, "min": 1.0e3, "max": 1.0e9, "step": 1000, "group": "Fragmentation"},
    {"key": "initial_utc", "label": "Initial UTC timestamp", "unit": "ISO-8601", "type": "text", "default": "2026-11-13T20:00:00Z", "group": "Timing"},
    {"key": "time_step_s", "label": "Numerical integration time step", "unit": "s", "type": "number", "default": 0.02, "min": 0.001, "max": 0.5, "step": 0.001, "group": "Timing"},
    {"key": "infrasound_propagation_mode", "label": "Infrasound propagation configuration", "unit": "", "type": "select", "default": "wind_adjusted", "options": ["wind_adjusted", "still_air"], "group": "Propagation"},
    {"key": "seismic_propagation_mode", "label": "Seismic propagation configuration", "unit": "", "type": "select", "default": "layered_crust", "options": ["layered_crust", "homogeneous_halfspace"], "group": "Propagation"},
    {"key": "network_preset", "label": "Virtual sensor network configuration", "unit": "", "type": "select", "default": "regional", "options": ["regional", "global", "dense_local"], "group": "Network"},
]

PARAM_BY_KEY = {item["key"]: item for item in PARAMETERS}
DEFAULT_PARAMS: dict[str, Any] = {item["key"]: item["default"] for item in PARAMETERS}

ADVANCED_DEFAULTS: dict[str, float] = {
    "acoustic_efficiency": 0.003,
    "seismic_coupling_efficiency": 2.0e-5,
    "luminous_efficiency": 0.04,
    "fragmentation_area_factor": 3.0,
}

PRESETS: list[dict[str, Any]] = [
    {
        "key": "chelyabinsk_like",
        "name": "Chelyabinsk-like airburst",
        "description": "Reduced-order scenario loosely bounded by the 2013 Chelyabinsk event. Not a reconstruction of the actual event.",
        "scenario_type": "meteor",
        "params": {
            "initial_latitude_deg": 55.15,
            "initial_longitude_deg": 61.4,
            "initial_altitude_km": 100.0,
            "initial_velocity_km_s": 19.0,
            "entry_angle_deg": 18.0,
            "entry_azimuth_deg": 275.0,
            "mass_kg": 1.2e7,
            "radius_m": 9.5,
            "density_kg_m3": 3300.0,
            "composition": "ordinary_chondrite",
            "drag_coefficient": 1.0,
            "ablation_coefficient_s2_m2": 1.0e-8,
            "fragmentation_threshold_pa": 4.0e5,
            "wind_speed_m_s": 30.0,
            "wind_direction_deg": 280.0,
            "network_preset": "regional",
        },
    },
    {
        "key": "tunguska_like",
        "name": "Tunguska-like airburst",
        "description": "Large low-angle airburst scenario. Illustrative, not a historical reconstruction.",
        "scenario_type": "meteor",
        "params": {
            "initial_latitude_deg": 60.9,
            "initial_longitude_deg": 101.9,
            "initial_altitude_km": 110.0,
            "initial_velocity_km_s": 15.0,
            "entry_angle_deg": 30.0,
            "entry_azimuth_deg": 95.0,
            "mass_kg": 1.0e8,
            "radius_m": 30.0,
            "density_kg_m3": 2200.0,
            "composition": "carbonaceous_chondrite",
            "drag_coefficient": 1.1,
            "fragmentation_threshold_pa": 2.0e5,
            "network_preset": "global",
        },
    },
    {
        "key": "small_fireball",
        "name": "Small fireball",
        "description": "Small body producing a short, weak airburst with limited sensor detection.",
        "scenario_type": "meteor",
        "params": {
            "initial_latitude_deg": 44.1,
            "initial_longitude_deg": -81.3,
            "initial_altitude_km": 95.0,
            "initial_velocity_km_s": 16.0,
            "entry_angle_deg": 45.0,
            "mass_kg": 400.0,
            "radius_m": 0.45,
            "fragmentation_threshold_pa": 2.0e6,
            "network_preset": "dense_local",
        },
    },
    {
        "key": "iron_meteorite",
        "name": "Iron meteorite",
        "description": "Strong iron body that may reach the ground with limited fragmentation.",
        "scenario_type": "meteor",
        "params": {
            "initial_latitude_deg": 35.0,
            "initial_longitude_deg": -110.0,
            "initial_altitude_km": 100.0,
            "initial_velocity_km_s": 14.0,
            "entry_angle_deg": 55.0,
            "mass_kg": 8000.0,
            "radius_m": 0.9,
            "density_kg_m3": 7800.0,
            "composition": "iron",
            "drag_coefficient": 0.7,
            "fragmentation_threshold_pa": 5.0e7,
            "network_preset": "regional",
        },
    },
    {
        "key": "ocean_airburst",
        "name": "Ocean airburst",
        "description": "High-energy airburst over open ocean with a sparse regional network.",
        "scenario_type": "meteor",
        "params": {
            "initial_latitude_deg": 0.0,
            "initial_longitude_deg": -150.0,
            "initial_altitude_km": 100.0,
            "initial_velocity_km_s": 20.0,
            "entry_angle_deg": 25.0,
            "mass_kg": 2.0e7,
            "radius_m": 12.0,
            "fragmentation_threshold_pa": 3.0e5,
            "network_preset": "global",
        },
    },
    {
        "key": "earthquake_comparison",
        "name": "Earthquake comparison",
        "description": "Moderate earthquake used to compare seismic and infrasound signatures.",
        "scenario_type": "earthquake",
        "params": {
            "initial_latitude_deg": 36.2,
            "initial_longitude_deg": 140.1,
            "network_preset": "regional",
        },
        "earthquake": {"magnitude": 5.2, "depth_km": 12.0},
    },
    {
        "key": "background_noise",
        "name": "Background noise",
        "description": "No source event; stations record instrument and environmental noise only.",
        "scenario_type": "background",
        "params": {"initial_latitude_deg": 44.1, "initial_longitude_deg": -81.3, "network_preset": "regional"},
    },
]


class ScenarioError(ValueError):
    """Raised when a scenario parameter is invalid."""


def _coerce_number(spec: dict[str, Any], value: Any) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise ScenarioError(f"Parameter '{spec['key']}' must be numeric") from exc
    if not math.isfinite(numeric):
        raise ScenarioError(f"Parameter '{spec['key']}' must be finite")
    if numeric < float(spec["min"]) or numeric > float(spec["max"]):
        raise ScenarioError(
            f"Parameter '{spec['key']}' must be between {spec['min']} and {spec['max']} {spec.get('unit', '')}"
        )
    return numeric


def normalize_params(overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate and merge the 24 scenario parameters with composition defaults."""
    incoming = dict(overrides or {})
    unknown = sorted(set(incoming) - set(PARAM_BY_KEY))
    if unknown:
        raise ScenarioError(f"Unknown scenario parameter(s): {', '.join(unknown)}")
    params: dict[str, Any] = {}
    for spec in PARAMETERS:
        raw = incoming.get(spec["key"], spec["default"])
        if spec["type"] == "number":
            params[spec["key"]] = _coerce_number(spec, raw)
        elif spec["type"] == "select":
            text = str(raw)
            if text not in (spec.get("options") or []):
                raise ScenarioError(f"Parameter '{spec['key']}' must be one of {spec['options']}")
            params[spec["key"]] = text
        else:
            params[spec["key"]] = str(raw)
    try:
        initial = datetime.fromisoformat(str(params["initial_utc"]).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ScenarioError("Parameter 'initial_utc' must be an ISO-8601 timestamp") from exc
    if initial.tzinfo is None:
        initial = initial.replace(tzinfo=timezone.utc)
    params["initial_utc"] = initial.astimezone(timezone.utc).isoformat()

    composition = COMPOSITIONS[params["composition"]]
    # Composition supplies defaults only where the caller did not explicitly
    # override the related physical parameter.
    if "density_kg_m3" not in incoming:
        params["density_kg_m3"] = composition["density_kg_m3"]
    if "ablation_coefficient_s2_m2" not in incoming:
        params["ablation_coefficient_s2_m2"] = composition["ablation_s2_m2"]
    if "fragmentation_threshold_pa" not in incoming:
        params["fragmentation_threshold_pa"] = composition["strength_pa"]
    params["_composition_defaults"] = {
        "strength_pa": composition["strength_pa"],
        "luminous_efficiency": composition["luminous_efficiency"],
    }
    return params


def normalize_advanced(overrides: dict[str, Any] | None = None) -> dict[str, float]:
    incoming = dict(overrides or {})
    unknown = sorted(set(incoming) - set(ADVANCED_DEFAULTS))
    if unknown:
        raise ScenarioError(f"Unknown advanced parameter(s): {', '.join(unknown)}")
    output: dict[str, float] = {}
    ranges = {
        "acoustic_efficiency": (1.0e-5, 0.2),
        "seismic_coupling_efficiency": (1.0e-9, 1.0e-2),
        "luminous_efficiency": (0.0, 0.5),
        "fragmentation_area_factor": (1.0, 10.0),
    }
    for key, default in ADVANCED_DEFAULTS.items():
        try:
            value = float(incoming.get(key, default))
        except (TypeError, ValueError) as exc:
            raise ScenarioError(f"Advanced parameter '{key}' must be numeric") from exc
        low, high = ranges[key]
        if not math.isfinite(value) or value < low or value > high:
            raise ScenarioError(f"Advanced parameter '{key}' must be between {low} and {high}")
        output[key] = value
    return output


def preset_catalog() -> list[dict[str, Any]]:
    return [
        {
            "key": preset["key"],
            "name": preset["name"],
            "description": preset["description"],
            "scenario_type": preset["scenario_type"],
            "params": {**DEFAULT_PARAMS, **preset.get("params", {})},
            "earthquake": preset.get("earthquake"),
        }
        for preset in PRESETS
    ]


def get_preset(key: str) -> dict[str, Any]:
    for preset in PRESETS:
        if preset["key"] == key:
            return preset
    raise ScenarioError(f"Unknown scenario preset: {key}")
