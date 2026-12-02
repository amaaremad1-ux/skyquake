"""Simulation-center orchestration: physics, observations, estimation, charts."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from . import MODEL_VERSION, PROVENANCE_LABEL
from . import classification as classification_module
from . import infrasound as infrasound_module
from . import localization as localization_module
from . import seismic as seismic_module
from .network import build_network
from .params import normalize_advanced, normalize_params
from .trajectory import simulate_entry

SCENARIO_TYPES = ["meteor", "earthquake", "background"]


def _line_chart(title: str, x: list[float], y: list[float], x_label: str, y_label: str, color: str | None = None) -> dict[str, Any]:
    return {
        "title": title,
        "kind": "line",
        "x_label": x_label,
        "y_label": y_label,
        "series": [{"name": title, "x": x, "y": y, **({"color": color} if color else {})}],
    }


def _bar_chart(title: str, labels: list[str], values: list[float], x_label: str, y_label: str) -> dict[str, Any]:
    return {
        "title": title,
        "kind": "bar",
        "x_label": x_label,
        "y_label": y_label,
        "series": [{"name": title, "x": labels, "y": values}],
    }


def _downsample(values: list[float], limit: int = 240) -> tuple[list[float], list[float]]:
    if not values:
        return [], []
    stride = max(1, math.ceil(len(values) / limit))
    indices = list(range(0, len(values), stride))
    if indices[-1] != len(values) - 1:
        indices.append(len(values) - 1)
    return [float(index) for index in indices], [float(values[index]) for index in indices]


def _build_charts(
    entry: dict[str, Any] | None,
    infrasound: dict[str, Any],
    seismic: dict[str, Any],
    localization: dict[str, Any],
) -> list[dict[str, Any]]:
    charts: list[dict[str, Any]] = []
    if entry:
        trajectory = entry["trajectory"]
        times = [sample["time_s"] for sample in trajectory]
        charts.append(_line_chart("Altitude profile", times, [sample["altitude_km"] for sample in trajectory], "Time (s)", "Altitude (km)", "#22d3ee"))
        charts.append(_line_chart("Velocity profile", times, [sample["velocity_km_s"] for sample in trajectory], "Time (s)", "Velocity (km/s)", "#a78bfa"))
        charts.append(_line_chart("Remaining mass", times, [sample["mass_kg"] for sample in trajectory], "Time (s)", "Mass (kg)", "#34d399"))
        energy = entry["energy_deposition_series"]
        charts.append(_line_chart("Energy deposition rate", energy["time_s"], energy["power_w"], "Time (s)", "Power (W)", "#f59e0b"))
        charts.append(_line_chart("Cumulative deposited energy", energy["time_s"], energy["cumulative_energy_j"], "Time (s)", "Energy (J)", "#fb7185"))

    waveform = infrasound.get("best_waveform")
    if waveform and waveform.get("time_s"):
        charts.append(_line_chart("Infrasound waveform", waveform["time_s"], waveform["pressure_pa"], "Time from picked onset (s)", "Pressure (Pa)", "#22d3ee"))
    spectrogram = infrasound.get("spectrogram")
    if spectrogram:
        charts.append(spectrogram)

    seismic_waveform = seismic.get("best_waveform")
    if seismic_waveform and seismic_waveform.get("time_s"):
        charts.append(_line_chart("Seismic waveform", seismic_waveform["time_s"], seismic_waveform["velocity_um_s"], "Time from picked P onset (s)", "Velocity (µm/s)", "#a78bfa"))

    infra_detected = [item for item in infrasound.get("stations", []) if item.get("detected")]
    if infra_detected:
        charts.append(
            _bar_chart(
                "Infrasound arrivals",
                [item["station_code"] for item in infra_detected],
                [item["picked_arrival_s"] for item in infra_detected],
                "Station",
                "Arrival after event (s)",
            )
        )
        charts.append(
            _bar_chart(
                "Infrasound SNR",
                [item["station_code"] for item in infra_detected],
                [item["snr_db"] for item in infra_detected],
                "Station",
                "SNR (dB)",
            )
        )
    seis_detected = [item for item in seismic.get("stations", []) if item.get("detected")]
    if seis_detected:
        charts.append(
            _bar_chart(
                "Seismic P arrivals",
                [item["station_code"] for item in seis_detected],
                [item["picked_p_arrival_s"] for item in seis_detected],
                "Station",
                "P arrival after event (s)",
            )
        )
        charts.append(
            _bar_chart(
                "Seismic S-P times",
                [item["station_code"] for item in seis_detected],
                [item["s_minus_p_s"] for item in seis_detected],
                "Station",
                "S − P (s)",
            )
        )

    residuals = localization.get("residuals") or []
    if residuals:
        charts.append(
            {
                "title": "Arrival-time residuals",
                "kind": "bar",
                "x_label": "Station",
                "y_label": "Residual (s)",
                "series": [
                    {
                        "name": "Observed − predicted",
                        "x": [item["station_code"] for item in residuals],
                        "y": [item["residual_s"] for item in residuals],
                    }
                ],
            }
        )
    candidates = localization.get("candidates") or []
    if candidates:
        charts.append(
            {
                "title": "Localization search",
                "kind": "scatter",
                "x_label": "Longitude (deg)",
                "y_label": "Latitude (deg)",
                "series": [
                    {
                        "name": "Coarse candidates",
                        "x": [item["longitude"] for item in candidates],
                        "y": [item["latitude"] for item in candidates],
                    }
                ],
            }
        )
    errors = localization.get("errors")
    if errors:
        charts.append(
            {
                "title": "Localization error budget",
                "kind": "bar",
                "x_label": "Metric",
                "y_label": "Kilometres",
                "series": [
                    {
                        "name": "Horizontal error",
                        "x": ["Location error", "95% uncertainty radius"],
                        "y": [
                            errors.get("horizontal_error_km") or 0.0,
                            (localization.get("uncertainty") or {}).get("horizontal_95pct_km") or 0.0,
                        ],
                    }
                ],
            }
        )
    return charts


def run_simulation(
    params_raw: dict[str, Any] | None = None,
    scenario_type: str = "meteor",
    advanced_raw: dict[str, Any] | None = None,
    seed: int = 42,
    scenario_name: str | None = None,
    stations_override: list[dict[str, Any]] | None = None,
    earthquake: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run one deterministic scenario end-to-end.

    The returned result is a complete synthetic experiment: ground truth,
    virtual observations, independent estimate, errors, uncertainty,
    classification and charts. It is not observed data.
    """
    scenario_type = str(scenario_type)
    if scenario_type not in SCENARIO_TYPES:
        raise ValueError(f"Scenario type must be one of {SCENARIO_TYPES}")
    params = normalize_params(params_raw)
    advanced = normalize_advanced(advanced_raw)
    stations = build_network(params, scenario_type, seed, stations_override)

    entry = None
    infrasound = None
    seismic = None
    ground_truth: dict[str, Any]
    scenario_label = scenario_name or scenario_type

    if scenario_type == "meteor":
        entry = simulate_entry(params, advanced, seed)
        ground_truth = entry["ground_truth"]
        infrasound = infrasound_module.simulate_infrasound(params, advanced, ground_truth, stations, seed)
        source = seismic_module.airburst_source(ground_truth, advanced)
        seismic = seismic_module.simulate_seismic(params, advanced, source, stations, seed)
    elif scenario_type == "earthquake":
        magnitude = float((earthquake or {}).get("magnitude", 5.2))
        depth = float((earthquake or {}).get("depth_km", 12.0))
        source = seismic_module.earthquake_source(params, magnitude, depth)
        ground_truth = {
            "event_type": "earthquake",
            "latitude": source["latitude"],
            "longitude": source["longitude"],
            "altitude_km": None,
            "depth_km": source["depth_km"],
            "time_s": 0.0,
            "utc": source["origin_utc"],
            "magnitude": magnitude,
            "magnitude_type": "scenario input (not an official magnitude)",
            "seismic_energy_j": source["seismic_energy_j"],
            "total_deposited_energy_j": source["seismic_energy_j"],
            "fragmentation_state": "not_applicable",
        }
        infrasound = {
            "model_version": "infrasound-1.0",
            "mode": params["infrasound_propagation_mode"],
            "source": {
                "latitude": source["latitude"],
                "longitude": source["longitude"],
                "altitude_km": None,
                "utc": source["origin_utc"],
                "deposited_energy_j": 0.0,
                "acoustic_efficiency": advanced["acoustic_efficiency"],
            },
            "stations": [
                {
                    **{key: station[key] for key in ("station_code", "name", "latitude", "longitude", "station_kind", "modalities")},
                    "detected": False,
                    "status": "no_airburst_source",
                    "reason": "Earthquake scenario: no airburst acoustic source is modeled. Weak seismo-acoustic coupling is not represented.",
                }
                for station in stations
            ],
            "best_waveform": None,
            "spectrogram": None,
            "summary": {"station_count": len(stations), "detected_count": 0, "detection_fraction": 0.0},
            "assumptions": ["Earthquake infrasound is not modeled in this reduced-order scenario."],
            "limitations": ["Absence of modeled infrasound is not evidence that a real earthquake produced none."],
        }
        seismic = seismic_module.simulate_seismic(params, advanced, source, stations, seed)
    else:  # background noise
        base = params
        now = datetime.fromisoformat(str(base["initial_utc"]).replace("Z", "+00:00"))
        ground_truth = {
            "event_type": "background_noise",
            "latitude": base["initial_latitude_deg"],
            "longitude": base["initial_longitude_deg"],
            "altitude_km": None,
            "depth_km": None,
            "time_s": 0.0,
            "utc": now.isoformat(),
            "total_deposited_energy_j": 1.0,
            "fragmentation_state": "not_applicable",
        }
        infrasound = infrasound_module.simulate_infrasound(params, {**advanced, "acoustic_efficiency": 1e-9}, ground_truth, stations, seed)
        source = {
            "source_type": "background",
            "latitude": ground_truth["latitude"],
            "longitude": ground_truth["longitude"],
            "depth_km": 0.0,
            "altitude_km": 0.0,
            "origin_utc": ground_truth["utc"],
            "seismic_energy_j": 0.0,
            "magnitude_equivalent": -2.0,
            "coupling_efficiency": 0.0,
            "altitude_coupling_factor": 0.0,
            "detectable": False,
            "reason": "Background-noise scenario: no seismic source is modeled.",
        }
        seismic = seismic_module.simulate_seismic(params, advanced, source, stations, seed)

    localization = localization_module.localize(infrasound, seismic, stations, seed)
    localization = localization_module.evaluate_localization(localization, ground_truth)
    classification = classification_module.classify(infrasound, seismic, localization, len(stations))
    charts = _build_charts(entry, infrasound, seismic, localization)
    timeline = _build_timeline(entry, ground_truth, infrasound, seismic, localization)

    infrasound_energy = float(infrasound.get("summary", {}).get("acoustic_energy_j") or 0.0)
    seismic_energy = float(seismic.get("source", {}).get("seismic_energy_j") or 0.0)
    return {
        "model_version": MODEL_VERSION,
        "provenance": {
            "label": PROVENANCE_LABEL,
            "note": "Generated by the SKYQUAKE X Meteor Impact & Multi-Physics Simulation Center. Not observed data, not a forecast, and not an operational product.",
            "synthetic": True,
        },
        "scenario": {
            "name": scenario_label,
            "type": scenario_type,
            "seed": int(seed),
            "params": {key: value for key, value in params.items() if not key.startswith("_")},
            "composition_defaults": params.get("_composition_defaults"),
            "advanced": advanced,
            "parameter_count": 24,
            "earthquake": earthquake,
        },
        "network": {
            "preset": params["network_preset"],
            "stations": stations,
            "station_count": len(stations),
            "infrasound_station_count": sum(1 for station in stations if "infrasound" in station["modalities"]),
            "seismic_station_count": sum(1 for station in stations if "seismic" in station["modalities"]),
        },
        "entry": entry,
        "ground_truth": ground_truth,
        "infrasound": infrasound,
        "seismic": seismic,
        "localization": localization,
        "classification": classification,
        "energy_budget": {
            "initial_kinetic_energy_j": (entry or {}).get("initial_kinetic_energy_j"),
            "deposited_energy_j": float(ground_truth.get("total_deposited_energy_j") or 0.0),
            "infrasound_energy_j": infrasound_energy,
            "seismic_energy_j": seismic_energy,
            "modeled_partition_note": "Acoustic and seismic energies are fractions of the modeled deposition, not measurements.",
        },
        "charts": charts,
        "timeline": timeline,
        "assumptions": [*infrasound.get("assumptions", []), *seismic.get("assumptions", [])],
        "limitations": [
            "Reduced-order physics: not an impact-hazard, meteorite-fall, or operational warning product.",
            "Virtual stations and all waveforms are synthetic.",
            "Independent localization uses a constant-celerity model; real atmospheric structure is not inverted.",
            *classification.get("limitations", []),
        ],
        "units": {
            "latitude_longitude": "degrees",
            "altitude": "km",
            "distance": "km",
            "time": "s unless stated otherwise",
            "energy": "J",
            "pressure": "Pa",
            "seismic_velocity": "µm/s",
        },
    }


def _build_timeline(
    entry: dict[str, Any] | None,
    ground_truth: dict[str, Any],
    infrasound: dict[str, Any],
    seismic: dict[str, Any],
    localization: dict[str, Any],
) -> list[dict[str, Any]]:
    from datetime import timedelta

    event_time = datetime.fromisoformat(str(ground_truth["utc"]).replace("Z", "+00:00"))
    events: list[dict[str, Any]] = [
        {
            "time_s": 0.0,
            "utc": event_time.isoformat(),
            "label": "Event origin (ground truth)",
            "kind": "truth",
            "detail": f"{ground_truth['event_type']} at {ground_truth['latitude']:.3f}, {ground_truth['longitude']:.3f}",
        }
    ]
    if entry:
        events.append(
            {
                "time_s": 0.0,
                "utc": (event_time - timedelta(seconds=ground_truth["time_s"])).isoformat(),
                "label": "Entry interface",
                "kind": "entry",
                "detail": f"{entry['initial_kinetic_energy_j']:.3e} J initial kinetic energy",
            }
        )
        for fragmentation in ground_truth.get("fragmentation_events", []):
            events.append(
                {
                    "time_s": fragmentation["time_s"],
                    "utc": (event_time - timedelta(seconds=ground_truth["time_s"]) + timedelta(seconds=fragmentation["time_s"])).isoformat(),
                    "label": "Fragmentation",
                    "kind": "fragmentation",
                    "detail": f"altitude {fragmentation['altitude_km']} km; q = {fragmentation['dynamic_pressure_pa']:.0f} Pa",
                }
            )
    infra_first = infrasound.get("summary", {}).get("first_detection_s")
    if infra_first:
        events.append(
            {
                "time_s": infra_first,
                "utc": (event_time + timedelta(seconds=infra_first)).isoformat(),
                "label": "First infrasound arrival",
                "kind": "infrasound",
                "detail": f"{infrasound.get('summary', {}).get('detected_count', 0)} station detections",
            }
        )
    seis_first = seismic.get("summary", {}).get("first_arrival_s")
    if seis_first:
        events.append(
            {
                "time_s": seis_first,
                "utc": (event_time + timedelta(seconds=seis_first)).isoformat(),
                "label": "First seismic P arrival",
                "kind": "seismic",
                "detail": f"{seismic.get('summary', {}).get('detected_count', 0)} station detections",
            }
        )
    if localization.get("status") == "estimated":
        estimate = localization["estimate"]
        events.append(
            {
                "time_s": None,
                "utc": estimate["utc"],
                "label": "Independent localization",
                "kind": "estimate",
                "detail": f"{localization['modality']} estimate; {localization['errors']['horizontal_error_km']:.1f} km error",
            }
        )
    events.sort(key=lambda item: (item["time_s"] is None, item["time_s"] or 0.0))
    return events
