"""Laboratory registry and validated execution entry point.

All 24 laboratories are synthetic/modeled experiments. The registry preserves
catalog metadata, validates incoming parameters against the declared schema,
and dispatches to a deterministic handler.
"""

from __future__ import annotations

from typing import Any

from .catalog import LABS
from . import handlers_experimental, handlers_intel, handlers_physical_a, handlers_physical_b, handlers_sensor_a, handlers_sensor_b


LAB_BY_KEY: dict[str, dict[str, Any]] = {lab["key"]: lab for lab in LABS}
LAB_BY_ID: dict[int, dict[str, Any]] = {int(lab["id"]): lab for lab in LABS}

HANDLERS = {
    "meteor-entry": handlers_physical_a.lab_meteor_entry,
    "earthquake-source": handlers_physical_a.lab_earthquake_source,
    "infrasound-propagation": handlers_physical_a.lab_infrasound_propagation,
    "seismic-waveform": handlers_physical_a.lab_seismic_waveform,
    "atmospheric-conditions": handlers_physical_b.lab_atmospheric_conditions,
    "optical-observation": handlers_physical_b.lab_optical_observation,
    "magnetic-observation": handlers_physical_b.lab_magnetic_observation,
    "satellite-observation": handlers_physical_b.lab_satellite_observation,
    "environmental-noise": handlers_sensor_a.lab_environmental_noise,
    "sensor-network": handlers_sensor_a.lab_sensor_network,
    "signal-processing": handlers_sensor_a.lab_signal_processing,
    "classification": handlers_sensor_a.lab_classification,
    "sensor-calibration": handlers_sensor_b.lab_sensor_calibration,
    "multi-event": handlers_sensor_b.lab_multi_event,
    "signal-quality": handlers_sensor_b.lab_signal_quality,
    "propagation-analysis": handlers_sensor_b.lab_propagation_analysis,
    "earth-digital-twin": handlers_intel.lab_earth_digital_twin,
    "multimodal-fusion": handlers_intel.lab_multimodal_fusion,
    "benchmark-arena": handlers_intel.lab_benchmark_arena,
    "mission-replay": handlers_intel.lab_mission_replay,
    "scenario-composer": handlers_experimental.lab_scenario_composer,
    "sensor-failure": handlers_experimental.lab_sensor_failure,
    "environmental-replay": handlers_experimental.lab_environmental_replay,
    "parameter-sensitivity": handlers_experimental.lab_parameter_sensitivity,
}


class LabInputError(ValueError):
    """Raised when a laboratory key or parameter is invalid."""


def list_labs() -> list[dict[str, Any]]:
    """Return catalog metadata without handler implementation details."""
    return [
        {
            "id": lab["id"],
            "key": lab["key"],
            "title": lab["title"],
            "category": lab["category"],
            "icon": lab["icon"],
            "tagline": lab["tagline"],
            "description": lab["description"],
            "modalities": lab["modalities"],
            "scientific_status": lab["scientific_status"],
            "presets": lab["presets"],
            "params": lab["params"],
            "provenance": "SYNTHETIC",
        }
        for lab in LABS
    ]


def get_lab(lab_key: str) -> dict[str, Any]:
    key = str(lab_key).strip().lower()
    if key not in LAB_BY_KEY:
        raise LabInputError(f"Unknown laboratory key: {lab_key}")
    lab = dict(LAB_BY_KEY[key])
    lab["provenance"] = "SYNTHETIC"
    return lab


def _coerce_parameter(spec: dict[str, Any], value: Any) -> Any:
    key = spec["key"]
    kind = spec.get("type", "number")
    if kind == "number":
        try:
            numeric = float(value)
        except (TypeError, ValueError) as exc:
            raise LabInputError(f"Parameter '{key}' must be numeric") from exc
        minimum = spec.get("min")
        maximum = spec.get("max")
        if minimum is not None and numeric < float(minimum):
            raise LabInputError(f"Parameter '{key}' below minimum {minimum}")
        if maximum is not None and numeric > float(maximum):
            raise LabInputError(f"Parameter '{key}' above maximum {maximum}")
        if isinstance(spec.get("default"), int) and float(numeric).is_integer():
            return int(numeric)
        return numeric
    if kind == "boolean":
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in {"1", "true", "yes", "on"}
        return bool(value)
    if kind == "select":
        options = spec.get("options") or []
        text = str(value)
        if options and text not in options:
            raise LabInputError(f"Parameter '{key}' must be one of {options}")
        return text
    return str(value)


def validate_params(lab_key: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    lab = get_lab(lab_key)
    incoming = dict(params or {})
    known = {spec["key"] for spec in lab["params"]}
    unknown = sorted(set(incoming) - known)
    if unknown:
        raise LabInputError(f"Unknown parameter(s) for '{lab_key}': {', '.join(unknown)}")
    merged: dict[str, Any] = {}
    for spec in lab["params"]:
        raw = incoming.get(spec["key"], spec["default"])
        merged[spec["key"]] = _coerce_parameter(spec, raw)
    return merged


def run_lab(lab_key: str, params: dict[str, Any] | None = None, seed: int = 42) -> dict[str, Any]:
    lab = get_lab(lab_key)
    if seed < 0 or seed > 2**32 - 1:
        raise LabInputError("Seed must be between 0 and 2^32 - 1")
    merged = validate_params(lab_key, params)
    handler = HANDLERS.get(lab["key"])
    if handler is None:
        raise LabInputError(f"No handler registered for laboratory: {lab_key}")
    output = handler(merged, int(seed))
    output["lab"] = {
        "id": lab["id"],
        "key": lab["key"],
        "title": lab["title"],
        "category": lab["category"],
        "tagline": lab["tagline"],
        "scientific_status": lab["scientific_status"],
        "presets": lab["presets"],
    }
    output["scientific_status"] = lab["scientific_status"]
    output["provenance"] = {
        "label": "SYNTHETIC",
        "note": (
            "Generated by the SKYQUAKE laboratory engine from the displayed parameters and seed. "
            "Not observed data, not a forecast, and not an operational product."
        ),
        "synthetic": True,
    }
    return output
